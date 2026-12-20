#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_research.py —— 可执行的多轮 Deep Research 执行器（仅标准库，无第三方依赖）

流程：Planner 规划 → 检索 → Searcher 抽取证据 → Critic 找缺口 → 循环 → Writer 成稿 → 引用校验

两种模式
--------
1) 离线演示（不调用模型、不联网，验证流程是否跑通）：
     python scripts/run_research.py --question "AI Agent 工作流产品现状" --out research-output/demo --demo

2) 真实模式（需要环境变量）：
     OPENAI_API_KEY   必填   —— 任意 OpenAI 兼容接口的 key
     OPENAI_BASE_URL  可选   —— 默认 https://api.openai.com/v1
     OPENAI_MODEL     可选   —— 默认 gpt-4o-mini（也可用 --model 覆盖）
     TAVILY_API_KEY   必填   —— 搜索源（要换搜索，改 web_search() 函数即可）
     python scripts/run_research.py --question "..." --out research-output/xxx --rounds 3 --max-queries 18

输出目录内容
------------
  plan.json      规划结果（子问题、查询词、大纲）
  sources.json   去重后的来源列表
  notes.json     抽取的事实（每条带来源编号）
  run_log.json   每轮查询、耗时、引用校验结果
  report.md      最终报告（带 [n] 引用与参考来源）
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PKG_ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = PKG_ROOT / "prompts"


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #
def log(msg: str):
    print(f"[run_research] {msg}", flush=True)


def load_prompt(name: str) -> str:
    path = PROMPTS_DIR / f"{name}.md"
    if not path.exists():
        raise SystemExit(f"[错误] 找不到提示词文件: {path}")
    return path.read_text(encoding="utf-8")


def post_json(url: str, payload: dict, headers: dict = None, timeout: int = 180) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_json_block(text: str) -> dict:
    """从模型输出里抠出 JSON（容忍 ```json 代码块与前后解释文字）。"""
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        start, end = t.find("{"), t.rfind("}")
        if start != -1 and end > start:
            return json.loads(t[start:end + 1])
        raise


# --------------------------------------------------------------------------- #
# 模型与搜索
# --------------------------------------------------------------------------- #
def call_llm(system: str, user: str, json_mode: bool = False, temperature: float = 0.2,
             max_tokens: int = 3000, retries: int = 3) -> str:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit("[错误] 未设置 OPENAI_API_KEY。离线体验请加 --demo；真实运行请先设置环境变量。")
    base = (os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("OPENAI_MODEL") or "gpt-4o-mini"
    url = f"{base}/chat/completions"

    payload = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    last_err = None
    for attempt in range(1, retries + 1):
        try:
            try:
                data = post_json(url, payload, headers={"Authorization": f"Bearer {api_key}"})
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", errors="replace")[:300]
                # 部分兼容接口不支持 response_format，去掉后重试一次
                if json_mode and e.code == 400:
                    payload.pop("response_format", None)
                    data = post_json(url, payload, headers={"Authorization": f"Bearer {api_key}"})
                else:
                    raise RuntimeError(f"HTTP {e.code}: {body}")
            return data["choices"][0]["message"]["content"] or ""
        except Exception as e:  # noqa: BLE001
            last_err = e
            wait = min(2 ** attempt, 8)
            log(f"模型调用失败（第 {attempt}/{retries} 次）：{e}；{wait}s 后重试")
            time.sleep(wait)
    raise SystemExit(f"[错误] 模型调用连续失败: {last_err}")


def web_search(query: str, k: int = 4) -> list:
    """Tavily 搜索。返回 [{title, url, content}]。要换搜索源只需改这里。"""
    api_key = os.environ.get("TAVILY_API_KEY")
    if not api_key:
        raise SystemExit("[错误] 未设置 TAVILY_API_KEY。离线体验请加 --demo；真实运行需要搜索源 key。")
    payload = {"api_key": api_key, "query": query, "max_results": k, "search_depth": "basic"}
    try:
        data = post_json("https://api.tavily.com/search", payload,
                         headers={"Authorization": f"Bearer {api_key}"}, timeout=60)
    except Exception as e:  # noqa: BLE001
        log(f"搜索失败，跳过该查询：{query}（{e}）")
        return []
    out = []
    for r in data.get("results", []) or []:
        url = r.get("url") or ""
        if not url:
            continue
        out.append({"title": (r.get("title") or url)[:200],
                    "url": url,
                    "content": (r.get("content") or "")[:1500]})
    return out


# --------------------------------------------------------------------------- #
# 真实模式：四个角色
# --------------------------------------------------------------------------- #
def plan_research(question: str, today: str) -> dict:
    user = f"研究问题：{question}\n当前日期：{today}\n请输出研究计划 JSON。"
    raw = call_llm(load_prompt("planner"), user, json_mode=True, temperature=0.3)
    plan = parse_json_block(raw)
    plan.setdefault("title", question)
    plan.setdefault("outline", [])
    plan.setdefault("sub_questions", [])
    for i, sq in enumerate(plan["sub_questions"], 1):
        sq.setdefault("id", f"q{i}")
        sq.setdefault("queries", [sq.get("question", "")])
    return plan


def extract_facts(sub_q: dict, snippets: list) -> list:
    blocks = []
    for s in snippets:
        blocks.append(f"[S{s['id']}] 标题：{s['title']}\nURL：{s['url']}\n内容：{s['content']}")
    user = (f"子问题：{sub_q['question']}\n\n检索片段：\n\n" + "\n\n".join(blocks) +
            "\n\n请输出证据事实 JSON（source 填 S 后面的数字，如 S3 就填 3）。")
    raw = call_llm(load_prompt("searcher"), user, json_mode=True, temperature=0.1)
    data = parse_json_block(raw)
    facts = []
    for f in data.get("facts", []) or []:
        try:
            src = int(f.get("source"))
        except (TypeError, ValueError):
            continue
        if any(s["id"] == src for s in snippets) and str(f.get("claim", "")).strip():
            facts.append({
                "qid": sub_q["id"],
                "claim": str(f["claim"]).strip(),
                "source": src,
                "confidence": str(f.get("confidence", "medium")),
                "as_of": str(f.get("as_of", "未注明")),
            })
    return facts


def critique(question: str, plan: dict, notes: list, today: str) -> dict:
    lines = []
    for sq in plan["sub_questions"]:
        fs = [n for n in notes if n["qid"] == sq["id"]]
        srcs = {n["source"] for n in fs}
        sample = "；".join(n["claim"][:60] for n in fs[:3]) or "（暂无）"
        lines.append(f"- {sq['id']}｜{sq['question']}｜事实 {len(fs)} 条｜来源 {len(srcs)} 个｜示例：{sample}")
    user = (f"研究问题：{question}\n当前日期：{today}\n\n子问题与证据：\n" + "\n".join(lines) +
            "\n\n请判断是否 ready，并给出 gaps（JSON）。")
    raw = call_llm(load_prompt("critic"), user, json_mode=True, temperature=0.0)
    data = parse_json_block(raw)
    data.setdefault("ready", False)
    data.setdefault("gaps", [])
    if data["ready"]:
        data["gaps"] = []
    return data


def write_report(question: str, plan: dict, notes: list, sources: list) -> str:
    facts_lines = []
    for n in notes:
        facts_lines.append(f"[S{n['source']}] {n['claim']}（置信度 {n['confidence']}，信息时间 {n['as_of']}）")
    src_lines = [f"S{s['id']}｜{s['title']}｜{s['url']}" for s in sources]
    outline = "\n".join(f"{i}. {h}" for i, h in enumerate(plan.get("outline", []), 1))
    user = (f"研究问题：{question}\n报告标题：{plan.get('title', question)}\n\n"
            f"章节大纲（按顺序写）：\n{outline}\n\n"
            f"证据事实（引用编号 = 方括号里的 S 编号，如 [S3] 写成 [3]）：\n" + "\n".join(facts_lines) +
            "\n\n来源列表：\n" + "\n".join(src_lines) + "\n\n请直接输出 Markdown 正文。")
    return call_llm(load_prompt("writer"), user, json_mode=False, temperature=0.4, max_tokens=6000)


# --------------------------------------------------------------------------- #
# 离线演示：不调模型、不联网
# --------------------------------------------------------------------------- #
def demo_plan(question: str) -> dict:
    return {
        "title": f"演示报告：{question}",
        "sub_questions": [
            {"id": "q1", "question": f"{question} 的整体现状与主要参与者",
             "queries": [f"{question} 现状", f"{question} 主要参与者"]},
            {"id": "q2", "question": f"{question} 的关键能力与差异点",
             "queries": [f"{question} 对比", f"{question} 核心能力"]},
            {"id": "q3", "question": f"{question} 的局限、风险与趋势",
             "queries": [f"{question} 风险", f"{question} 趋势"]},
        ],
        "outline": ["背景与现状", "关键能力与差异", "局限、风险与趋势"],
    }


def demo_search(query: str, k: int = 2) -> list:
    digest = hashlib.md5(query.encode("utf-8")).hexdigest()[:8]
    out = []
    for i in range(1, k + 1):
        out.append({
            "title": f"演示资料 {i}：{query}",
            "url": f"https://example.com/demo/{digest}-{i}",
            "content": (f"这是一条用于验证流程的合成片段（非真实信息）。主题：{query}。"
                        f"要点一：与「{query}」相关的参与方较多，公开资料口径不一。"
                        f"要点二：该方向仍处于早期阶段，需要以真实来源核实。"),
        })
    return out


def demo_extract(sub_q: dict, snippets: list) -> list:
    facts = []
    for s in snippets:
        for sent in re.split(r"(?<=。)", s["content"]):
            sent = sent.strip()
            if sent.startswith("要点"):
                facts.append({"qid": sub_q["id"], "claim": f"（演示）{sent}", "source": s["id"],
                              "confidence": "medium", "as_of": "未注明"})
                break
    return facts[:2]


def demo_write(question: str, plan: dict, notes: list, sources: list) -> str:
    lines = ["## 执行摘要", "",
             f"> 本文由 `--demo` 模式生成，内容为合成示例，仅用于验证流程，不代表真实结论。主题：{question}。", ""]
    for i, chapter in enumerate(plan["outline"]):
        lines += [f"## {chapter}", ""]
        sq = plan["sub_questions"][i] if i < len(plan["sub_questions"]) else None
        fs = [n for n in notes if sq and n["qid"] == sq["id"]] or notes[:2]
        for n in fs:
            lines.append(f"- {n['claim']} [{n['source']}]")
        lines.append("")
    lines += ["## 局限与未解决问题", "",
              "- 演示模式未调用真实模型与搜索，所有事实均为合成内容；",
              "- 真实使用时请配置 OPENAI_API_KEY 与 TAVILY_API_KEY 后重跑。", ""]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def finalize_report(question: str, plan: dict, notes: list, sources: list, body: str):
    """拼标题、校验引用、追加参考来源。返回 (markdown, citation_stats)。"""
    cited = []
    unknown = []
    for m in re.finditer(r"\[(\d+)\]", body):
        n = int(m.group(1))
        if 1 <= n <= len(sources):
            if n not in cited:
                cited.append(n)
        elif n not in unknown:
            unknown.append(n)

    by_id = {s["id"]: s for s in sources}
    md = [f"# {plan.get('title') or question}", "", body.strip(), ""]
    if cited:
        md += ["## 参考来源", ""]
        for n in sorted(cited):
            s = by_id[n]
            md.append(f"- [{n}] {s['title']} — {s['url']}")
        md.append("")
    stats = {"cited_sources": len(cited), "unknown_citations": unknown,
             "total_sources": len(sources)}
    return "\n".join(md).rstrip() + "\n", stats


def main():
    p = argparse.ArgumentParser(description="多轮 Deep Research 执行器")
    p.add_argument("--question", required=True, help="研究问题（开放式，一到两句话）")
    p.add_argument("--out", required=True, help="输出目录")
    p.add_argument("--rounds", type=int, default=3, help="最多几轮（默认 3）")
    p.add_argument("--max-queries", type=int, default=18, help="总查询次数预算（默认 18）")
    p.add_argument("--queries-per-subq", type=int, default=2, help="每个子问题首轮最多用几个查询词（默认 2）")
    p.add_argument("--results-per-query", type=int, default=4, help="每个查询取几条结果（默认 4）")
    p.add_argument("--model", default="", help="覆盖 OPENAI_MODEL")
    p.add_argument("--demo", action="store_true", help="离线演示模式：不调用模型、不联网")
    args = p.parse_args()

    if args.model:
        os.environ["OPENAI_MODEL"] = args.model

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    t0 = time.time()

    # ---------- 1. 规划 ----------
    if args.demo:
        plan = demo_plan(args.question)
    else:
        log("Planner：生成研究计划 ...")
        plan = plan_research(args.question, today)
    (out_dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"计划：{len(plan['sub_questions'])} 个子问题，{len(plan['outline'])} 个章节")

    # ---------- 2. 循环：检索 → 抽取 → 反思 ----------
    sources, notes = [], []
    seen_urls = set()
    budget = args.max_queries
    round_logs = []
    critic_result = {"ready": False, "gaps": []}

    for rnd in range(1, args.rounds + 1):
        if budget <= 0:
            log("查询预算用尽，结束循环")
            break
        rlog = {"round": rnd, "queries": [], "new_sources": 0, "new_facts": 0}

        if rnd == 1:
            targets = [(sq, sq["queries"][:args.queries_per_subq]) for sq in plan["sub_questions"]]
        else:
            by_id = {sq["id"]: sq for sq in plan["sub_questions"]}
            targets = [(by_id.get(g.get("sub_question_id"), {"id": "q?", "question": "补充"}),
                        g.get("queries", [])[:2])
                       for g in critic_result.get("gaps", [])]

        for sq, queries in targets:
            snippets = []
            for q in queries:
                if budget <= 0:
                    break
                budget -= 1
                rlog["queries"].append(q)
                hits = demo_search(q, 2) if args.demo else web_search(q, args.results_per_query)
                for h in hits:
                    if h["url"] in seen_urls:
                        continue
                    seen_urls.add(h["url"])
                    src = {"id": len(sources) + 1, "title": h["title"], "url": h["url"], "content": h["content"]}
                    sources.append(src)
                    snippets.append(src)
                    rlog["new_sources"] += 1
            if snippets:
                facts = demo_extract(sq, snippets) if args.demo else extract_facts(sq, snippets)
                notes.extend(facts)
                rlog["new_facts"] += len(facts)
                log(f"第 {rnd} 轮｜{sq['id']}：新增来源 {len(snippets)}，事实 {len(facts)}")
            else:
                log(f"第 {rnd} 轮｜{sq['id']}：无新来源")

        round_logs.append(rlog)
        if args.demo:
            covered = {n["qid"] for n in notes}
            missing = [sq["id"] for sq in plan["sub_questions"] if sq["id"] not in covered]
            critic_result = {"ready": not missing, "gaps": [],
                             "comment": "演示模式：所有子问题均有事实" if not missing else "仍有子问题缺事实"}
        else:
            log(f"Critic：检查第 {rnd} 轮证据 ...")
            critic_result = critique(args.question, plan, notes, today)
        log(f"Critic 判断：ready={critic_result.get('ready')}，gaps={len(critic_result.get('gaps', []))}")
        if critic_result.get("ready"):
            break

    (out_dir / "sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "notes.json").write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")

    if not notes:
        log("警告：没有收集到任何事实，仍生成占位报告")

    # ---------- 3. 写作与引用校验 ----------
    log("Writer：撰写报告 ...")
    body = demo_write(args.question, plan, notes, sources) if args.demo else write_report(args.question, plan, notes, sources)
    md, stats = finalize_report(args.question, plan, notes, sources, body)
    (out_dir / "report.md").write_text(md, encoding="utf-8")

    elapsed = round(time.time() - t0, 1)
    run_log = {
        "mode": "demo" if args.demo else "real",
        "question": args.question,
        "date": today,
        "elapsed_sec": elapsed,
        "queries_used": sum(len(r["queries"]) for r in round_logs),
        "rounds": round_logs,
        "critic_last": critic_result,
        "citations": stats,
        "facts": len(notes),
    }
    (out_dir / "run_log.json").write_text(json.dumps(run_log, ensure_ascii=False, indent=2), encoding="utf-8")

    log(f"完成：{len(sources)} 个来源，{len(notes)} 条事实，耗时 {elapsed}s")
    log(f"引用校验：被引用来源 {stats['cited_sources']}/{stats['total_sources']}，"
        f"无效引用编号 {stats['unknown_citations'] or '无'}")
    log(f"报告：{out_dir / 'report.md'}")
    if args.demo:
        log("提示：这是离线演示。真实运行请设置 OPENAI_API_KEY 与 TAVILY_API_KEY 后去掉 --demo。")


if __name__ == "__main__":
    main()

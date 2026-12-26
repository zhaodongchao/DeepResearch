#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
merge_notes.py —— 合并 notes/*.json，生成 sources.json 与 facts.json，并打印覆盖表

用法：
  python scripts/merge_notes.py --run demo-run/ess-storage-2026
  python scripts/merge_notes.py --run <run_dir> --min-facts 2

行为：
  - 读取 <run_dir>/plan.json 的子问题清单与 <run_dir>/notes/*.json
  - 校验每条事实：必须有 claim 与 http(s) 的 source_url，否则丢弃并计数
  - 按 URL 去重编号，来源编号 1..N 写入 sources.json
  - 事实汇总写入 facts.json（fid / qid / claim / source / confidence / as_of）
  - 打印每个子问题的事实数、独立来源数、置信度分布
  - 任一子问题事实数 < --min-facts 时退出码为 1（供主控决定是否让 Critic 补搜）
"""
import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

VALID_CONF = {"high", "medium", "low"}


def norm_url(u: str) -> str:
    u = (u or "").strip()
    if "#" in u:
        u = u.split("#", 1)[0]
    return u.rstrip("/")


def main():
    p = argparse.ArgumentParser(description="合并 notes/*.json → sources.json + facts.json")
    p.add_argument("--run", required=True, help="运行目录（含 plan.json 与 notes/）")
    p.add_argument("--min-facts", type=int, default=2, help="每个子问题最少事实数（默认 2）")
    p.add_argument("--fresh", action="store_true", help="忽略已有 sources.json，全部重新编号（默认沿用已有编号，保证多轮引用稳定）")
    args = p.parse_args()

    run = Path(args.run)
    plan_path = run / "plan.json"
    notes_dir = run / "notes"
    if not plan_path.exists():
        raise SystemExit(f"[错误] 找不到 {plan_path}")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    subqs = plan.get("sub_questions", [])

    sources, src_index = [], {}
    facts, dropped = [], 0
    queries_used = defaultdict(list)

    # 多轮运行：沿用已有 sources.json 的编号，新来源从 max(id)+1 开始，保证旧报告引用不漂移
    if (run / "sources.json").exists() and not args.fresh:
        try:
            for s in json.loads((run / "sources.json").read_text(encoding="utf-8")):
                u = norm_url(s["url"])
                sid = int(s["id"])
                src_index[u] = sid
                sources.append({"id": sid, "title": s.get("title", u), "url": u})
            if sources:
                print(f"[i] 沿用已有来源编号 {len(sources)} 个（--fresh 可重新编号）")
        except Exception as e:  # noqa: BLE001
            print(f"[警告] 读取已有 sources.json 失败，重新编号: {e}")
            sources, src_index = [], {}

    files = sorted(notes_dir.glob("*.json")) if notes_dir.exists() else []
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            print(f"[警告] 跳过无法解析的 {f.name}: {e}")
            continue
        qid = str(data.get("sub_question_id") or f.stem)
        for q in data.get("queries") or []:
            if q not in queries_used[qid]:
                queries_used[qid].append(str(q))
        for fact in data.get("facts") or []:
            claim = str(fact.get("claim", "")).strip()
            url = norm_url(fact.get("source_url", ""))
            if not claim or not url.startswith(("http://", "https://")):
                dropped += 1
                continue
            if url not in src_index:
                sid = max((s["id"] for s in sources), default=0) + 1
                src_index[url] = sid
                sources.append({"id": sid, "title": str(fact.get("source_title") or url).strip(), "url": url})
            conf = str(fact.get("confidence", "medium")).lower()
            if conf not in VALID_CONF:
                conf = "medium"
            facts.append({
                "fid": f"f{len(facts) + 1:03d}",
                "qid": qid,
                "claim": claim,
                "value": str(fact.get("value", "") or ""),
                "as_of": str(fact.get("as_of", "") or "未注明"),
                "source": src_index[url],
                "confidence": conf,
            })

    (run / "sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8")
    by_qid = defaultdict(int)
    for x in facts:
        by_qid[x["qid"]] += 1
    (run / "facts.json").write_text(json.dumps({
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "total_facts": len(facts),
        "total_sources": len(sources),
        "by_qid": dict(by_qid),
        "facts": facts,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------- 覆盖表 ----------
    print(f"运行目录: {run}")
    print(f"笔记文件: {len(files)} | 事实: {len(facts)} | 去重来源: {len(sources)} | 丢弃(缺 claim 或 URL): {dropped}")
    print(f"\n{'子问题':<6}{'事实':>4}{'独立来源':>8}{'高/中/低':>12}{'查询数':>6}  状态")
    print("-" * 62)
    short = []
    for sq in subqs:
        qid = sq.get("id", "?")
        fs = [x for x in facts if x["qid"] == qid]
        srcs = {x["source"] for x in fs}
        h = sum(1 for x in fs if x["confidence"] == "high")
        m = sum(1 for x in fs if x["confidence"] == "medium")
        l = sum(1 for x in fs if x["confidence"] == "low")
        ok = len(fs) >= args.min_facts and len(srcs) >= 2
        status = "OK" if ok else f"不足(<{args.min_facts}条或<2来源)"
        if not ok:
            short.append(qid)
        print(f"{qid:<6}{len(fs):>4}{len(srcs):>8}{f'{h}/{m}/{l}':>12}{len(queries_used.get(qid, [])):>6}  {status}")
    print("-" * 62)
    print(f"总查询数: {sum(len(v) for v in queries_used.values())}")
    if short:
        print(f"[注意] 证据不足的子问题: {', '.join(short)} —— 建议交给 Critic 判断是否补搜")
        sys.exit(1)
    print("[通过] 所有子问题证据覆盖达标")


if __name__ == "__main__":
    main()

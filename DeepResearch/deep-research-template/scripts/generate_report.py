#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generate_report.py —— 通用报告生成器

读取一个调研项目目录下的 outline.yaml + fields.yaml + results/*.json，生成 report.md。

用法：
  python scripts/generate_report.py --topic-dir projects/ai-agent-products
  python scripts/generate_report.py --topic-dir projects/ai-agent-products --summary-fields github_stars,pricing
  python scripts/generate_report.py --topic-dir projects/xxx --out projects/xxx/report.md --title "自定义标题"

特性：
  - 兼容扁平 JSON 与按分类嵌套 JSON（basic_info / 商业信息 等）
  - 跳过值含 [不确定] 的字段、uncertain 数组中的字段、空值
  - 目录带锚点链接与摘要字段；正文按 fields.yaml 的分类与字段顺序展开
  - 未在 fields.yaml 中定义的字段归入「其他信息」
"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.stderr.write("[错误] 缺少 PyYAML，请先执行: pip install pyyaml\n")
    sys.exit(2)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CATEGORY_MAPPING = {
    "基本信息": ["basic_info", "basic_information", "基本信息"],
    "技术特性": ["technical_features", "technical_characteristics", "技术特性"],
    "核心能力": ["core_capabilities", "key_capabilities", "核心能力"],
    "性能指标": ["performance_metrics", "performance", "性能指标"],
    "里程碑意义": ["milestone_significance", "milestones", "里程碑意义"],
    "商业信息": ["business_info", "commercial_info", "商业信息"],
    "竞争与生态": ["competition_ecosystem", "competition", "竞争与生态"],
    "生态与风险": ["ecosystem_risk", "ecosystem_and_risk", "生态与风险"],
    "历史沿革": ["history", "历史沿革"],
    "市场定位": ["market_positioning", "market", "市场定位"],
}
_NESTED_KEYS = {k for keys in CATEGORY_MAPPING.values() for k in keys}
_SKIP_KEYS = {"_source_file", "uncertain"}
_PREFERRED_SUMMARY = ["github_stars", "stars", "release_date", "pricing", "valuation",
                      "score", "user_scale", "category", "target_users"]
_LABELS = {"github_stars": "Stars", "stars": "Stars", "release_date": "发布时间", "pricing": "定价",
           "valuation": "估值", "score": "评分", "user_scale": "用户规模", "category": "分类",
           "target_users": "目标用户", "name": "名称"}


def norm(text: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", str(text).lower())


def anchor(text: str) -> str:
    s = str(text).strip().lower()
    s = re.sub(r"[^\w\u4e00-\u9fff\- ]", "", s)
    return s.replace(" ", "-") or "item"


def fmt_value(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "是" if v else "否"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return v.strip()
    if isinstance(v, list):
        if not v:
            return ""
        if all(isinstance(x, dict) for x in v):
            return "；".join(" | ".join(f"{k}: {fmt_value(val)}" for k, val in x.items()) for x in v)
        return "、".join(fmt_value(x) for x in v)
    if isinstance(v, dict):
        return "；".join(f"{k}: {fmt_value(val)}" for k, val in v.items())
    return str(v)


def flatten(data: dict) -> dict:
    out = {}
    for k, v in data.items():
        if k in _SKIP_KEYS:
            continue
        if k in _NESTED_KEYS and isinstance(v, dict):
            out.update(flatten(v))
        else:
            out[k] = v
    return out


def is_uncertain(field, value, uncertain_list):
    if field in uncertain_list:
        return True
    if isinstance(value, str) and "[不确定]" in value:
        return True
    if value is None or value == "" or value == [] or value == {}:
        return True
    return False


def load_fields(path: Path):
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cats = []
    for c in data.get("field_categories", []) or []:
        fields = [f for f in (c.get("fields") or []) if f.get("name")]
        cats.append({"category": c.get("category", "未分类"), "fields": fields})
    return cats


def load_outline(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def find_result(item: dict, results):
    name = str(item.get("name", "")).strip()
    key = norm(name)
    for p, d in results:
        if norm(p.stem) == key:
            return d
    for p, d in results:
        flat = flatten(d)
        if norm(flat.get("name", "")) == key and key:
            return d
    return None


def pick_summary_fields(cats, results, explicit):
    if explicit:
        return [s.strip() for s in explicit.split(",") if s.strip()]
    flats = [flatten(d) for _, d in results]
    n = len(flats) or 1

    def short_scalar(field):
        vals = [f.get(field) for f in flats if field in f and not is_uncertain(field, f.get(field), [])]
        if len(vals) < max(1, n // 2):
            return False
        return all(isinstance(v, (str, int, float)) and len(str(v)) <= 40 for v in vals)

    chosen = [f for f in _PREFERRED_SUMMARY if short_scalar(f)][:2]
    if chosen:
        return chosen
    for c in cats:
        for f in c["fields"]:
            if f["name"] != "name" and short_scalar(f["name"]):
                chosen.append(f["name"])
                if len(chosen) >= 2:
                    return chosen
    return chosen


def build_report(topic_dir: Path, summary_fields=None, title=None) -> str:
    outline = load_outline(topic_dir / "outline.yaml")
    cats = load_fields(topic_dir / "fields.yaml")
    results_dir = topic_dir / "results"
    results = []
    for p in sorted(results_dir.glob("*.json")):
        try:
            results.append((p, json.loads(p.read_text(encoding="utf-8"))))
        except Exception as e:  # noqa: BLE001
            print(f"[警告] 跳过无法解析的 JSON: {p.name} ({e})")

    items = outline.get("items") or []
    topic = title or outline.get("topic") or topic_dir.name
    defined = {f["name"] for c in cats for f in c["fields"]}
    summary_fields = pick_summary_fields(cats, results, summary_fields)

    rows = []
    anchors = {}
    missing_items = []
    for idx, item in enumerate(items, 1):
        name = str(item.get("name", f"item-{idx}")).strip()
        data = find_result(item, results)
        if data is None:
            missing_items.append(name)
            continue
        flat = flatten(data)
        uncertain = data.get("uncertain") if isinstance(data.get("uncertain"), list) else []
        a = anchor(name)
        if a in anchors:
            anchors[a] += 1
            a = f"{a}-{anchors[a]}"
        else:
            anchors[a] = 1
        rows.append({"name": name, "flat": flat, "uncertain": uncertain, "anchor": a})

    out = [f"# {topic}", ""]
    out.append(f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')} ｜ 对象数：{len(rows)} ｜ "
               f"字段定义：{len(defined)} 个 ｜ 数据来源：`results/*.json`")
    if missing_items:
        out.append(f"> 缺少结果的对象：{'、'.join(missing_items)}")
    out += ["", "## 目录", ""]

    for i, r in enumerate(rows, 1):
        parts = []
        for f in summary_fields:
            v = r["flat"].get(f)
            if not is_uncertain(f, v, r["uncertain"]):
                parts.append(f"{_LABELS.get(f, f)}: {fmt_value(v)}")
        suffix = (" - " + " | ".join(parts)) if parts else ""
        out.append(f"{i}. [{r['name']}](#{r['anchor']}){suffix}")
    out += ["", "---", ""]

    total_fields = 0
    skipped = 0
    for r in rows:
        flat = r["flat"]
        out += [f"## {r['name']}", ""]
        used = set()
        for c in cats:
            lines = []
            for f in c["fields"]:
                fn = f["name"]
                if fn not in flat:
                    continue
                val = flat[fn]
                if is_uncertain(fn, val, r["uncertain"]):
                    skipped += 1
                    continue
                text = fmt_value(val)
                if not text:
                    skipped += 1
                    continue
                lines.append(f"- **{fn}**: {text}")
                used.add(fn)
                total_fields += 1
            if lines:
                out += [f"### {c['category']}", ""] + lines + [""]

        extras = [k for k in flat if k not in defined and k not in used and not is_uncertain(k, flat[k], r["uncertain"])]
        if extras:
            out += ["### 其他信息", ""]
            for k in extras:
                out.append(f"- **{k}**: {fmt_value(flat[k])}")
                total_fields += 1
            out.append("")

        if r["uncertain"]:
            out += [f"> 不确定字段（已跳过）：{', '.join(str(x) for x in r['uncertain'])}", ""]
        out += ["---", ""]

    print(f"[统计] 对象 {len(rows)}/{len(items)}，写入字段 {total_fields} 个，跳过不确定/空值 {skipped} 个，"
          f"目录摘要字段：{', '.join(summary_fields) or '（无）'}")
    return "\n".join(out).rstrip() + "\n"


def main():
    p = argparse.ArgumentParser(description="从 outline/fields/results 生成 report.md")
    p.add_argument("--topic-dir", required=True, help="调研项目目录（含 outline.yaml / fields.yaml / results/）")
    p.add_argument("--out", default="", help="输出路径（默认 <topic-dir>/report.md）")
    p.add_argument("--summary-fields", default="", help="目录摘要字段，逗号分隔；留空自动挑选")
    p.add_argument("--title", default="", help="报告标题（默认取 outline.yaml 的 topic）")
    args = p.parse_args()

    topic_dir = Path(args.topic_dir)
    for need in ("outline.yaml", "fields.yaml"):
        if not (topic_dir / need).exists():
            print(f"[错误] 找不到 {topic_dir / need}")
            sys.exit(1)

    md = build_report(topic_dir, args.summary_fields or None, args.title or None)
    out_path = Path(args.out) if args.out else topic_dir / "report.md"
    out_path.write_text(md, encoding="utf-8")
    print(f"[完成] 报告已写入: {out_path}")


if __name__ == "__main__":
    main()

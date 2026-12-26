#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_citations.py —— 校验 report.md 的 [n] 引用与 sources.json 是否一致

用法：
  python scripts/check_citations.py --run <run_dir>
  python scripts/check_citations.py --run <run_dir> --fix     # 用被引用的来源重写「参考来源」章节

规则：
  - [n] 的 n 必须在 sources.json 的 id 范围内，否则记入 invalid（退出码 1）
  - 报告里没有任何引用但存在来源 → 记入 warning（退出码 1）
  - --fix 会删除已有「## 参考来源」并按被引用编号重写；未写参考来源时直接追加
  - 结果写入 <run_dir>/citation_report.json
"""
import argparse
import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REF_RE = re.compile(r"\[(\d+)\]")


def strip_ref_section(text: str) -> str:
    m = re.search(r"\n##\s*参考来源\s*\n", text)
    return text[:m.start()].rstrip() + "\n" if m else text


def main():
    p = argparse.ArgumentParser(description="校验并可选修复 report.md 的引用")
    p.add_argument("--run", required=True, help="运行目录")
    p.add_argument("--fix", action="store_true", help="按被引用来源重写「参考来源」章节")
    args = p.parse_args()

    run = Path(args.run)
    report_path, sources_path = run / "report.md", run / "sources.json"
    for f in (report_path, sources_path):
        if not f.exists():
            raise SystemExit(f"[错误] 找不到 {f}")
    report = report_path.read_text(encoding="utf-8")
    sources = json.loads(sources_path.read_text(encoding="utf-8"))
    by_id = {int(s["id"]): s for s in sources}

    body = strip_ref_section(report) if args.fix else report
    nums = [int(m.group(1)) for m in REF_RE.finditer(body)]
    invalid = sorted({n for n in nums if n not in by_id})
    cited = sorted({n for n in nums if n in by_id})
    uncited = sorted(set(by_id) - set(cited))
    missing_high = sorted({n for n in cited if n in by_id})  # placeholder for future checks

    # 连续编号压缩成 [1][2][3] → [1-3] 仅用于展示，不改写正文
    def ranges(xs):
        out, i = [], 0
        while i < len(xs):
            j = i
            while j + 1 < len(xs) and xs[j + 1] == xs[j] + 1:
                j += 1
            out.append(str(xs[i]) if i == j else f"{xs[i]}-{xs[j]}")
            i = j + 1
        return ", ".join(out) or "无"

    result = {
        "report": str(report_path),
        "total_sources": len(sources),
        "cited_count": len(cited),
        "uncited_count": len(uncited),
        "invalid_citations": invalid,
        "cited_ids": cited,
        "uncited_ids": uncited,
        "citation_marks": len(nums),
        "fixed": False,
    }

    if args.fix:
        new = strip_ref_section(report).rstrip() + "\n"
        if cited:
            new += "\n## 参考来源\n\n"
            for n in cited:
                new += f"- [{n}] {by_id[n]['title']} — {by_id[n]['url']}\n"
        report_path.write_text(new, encoding="utf-8")
        result["fixed"] = True

    (run / "citation_report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"报告: {report_path}")
    print(f"来源总数: {len(sources)} | 被引用: {len(cited)} | 未引用: {len(uncited)} | 正文引用标记: {len(nums)} 处")
    print(f"被引用编号: {ranges(cited)}")
    if uncited:
        print(f"未引用来源: {ranges(uncited)}（正常现象：证据未被写入正文）")
    if invalid:
        print(f"[错误] 无效引用编号（不在 sources.json 中）: {invalid}")
    if not cited and sources:
        print("[错误] 正文没有任何有效引用")
    if args.fix:
        print(f"[已修复] 参考来源已按被引用编号重写（{len(cited)} 条）")

    if invalid or (not cited and sources):
        sys.exit(1)
    print("[通过] 引用校验通过")


if __name__ == "__main__":
    main()

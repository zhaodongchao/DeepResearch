#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
init_topic.py —— 从模板创建一个调研项目目录

用法：
  python scripts/init_topic.py --topic "AI Agent 工作流产品" --slug ai-agent-products --out ./projects
  python scripts/init_topic.py --topic "固态电池" --slug solid-state-battery --out ./projects --force

产物：
  <out>/<slug>/outline.yaml   （已替换 {{TOPIC}} / {{DATE}} / {{SLUG}}）
  <out>/<slug>/fields.yaml
  <out>/<slug>/results/       （空目录）
"""
import argparse
import re
import sys
from datetime import date
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PKG_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = PKG_ROOT / "template"


def slugify(text: str) -> str:
    s = text.strip().lower()
    s = re.sub(r"[^\w\u4e00-\u9fff]+", "-", s)
    return s.strip("-") or "topic"


def main():
    p = argparse.ArgumentParser(description="从模板创建调研项目目录")
    p.add_argument("--topic", required=True, help="调研主题（中文或英文均可）")
    p.add_argument("--slug", default="", help="目录名（默认由 topic 生成）")
    p.add_argument("--out", default="projects", help="项目根目录（默认 ./projects）")
    p.add_argument("--force", action="store_true", help="目录已存在时覆盖模板文件")
    args = p.parse_args()

    slug = args.slug.strip() or slugify(args.topic)
    dest = Path(args.out) / slug
    if dest.exists() and not args.force:
        print(f"[提示] 目录已存在: {dest}（加 --force 可覆盖模板文件，不会删除 results）")
    (dest / "results").mkdir(parents=True, exist_ok=True)

    today = date.today().isoformat()
    mapping = {"{{TOPIC}}": args.topic, "{{DATE}}": today, "{{SLUG}}": slug}
    for name in ("outline.yaml", "fields.yaml"):
        src = TEMPLATE_DIR / name
        text = src.read_text(encoding="utf-8")
        for k, v in mapping.items():
            text = text.replace(k, v)
        (dest / name).write_text(text, encoding="utf-8")
        print(f"[生成] {dest / name}")

    print(f"""
下一步：
  1. 编辑 {dest / 'outline.yaml'}，把「对象 A/B/C」换成真实调研对象
  2. 编辑 {dest / 'fields.yaml'}，按主题增删字段（required 字段必须采到）
  3. 按 README 的「场景 B」用子代理逐项调研，结果写入 {dest / 'results'}/
  4. 校验：python scripts/validate_json.py -f {dest / 'fields.yaml'} -d {dest / 'results'}
  5. 出报告：python scripts/generate_report.py --topic-dir {dest}
""")


if __name__ == "__main__":
    main()

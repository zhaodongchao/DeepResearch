#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_charts.py —— 读取 charts.json，渲染 SVG 图表（柱状图 bar / 折线图 line），零第三方依赖

用法：
  python scripts/make_charts.py --run <run_dir>            # 读 <run_dir>/charts.json → <run_dir>/charts/*.svg
  python scripts/make_charts.py --spec charts.json --out charts

charts.json 结构：
{
  "charts": [
    {
      "id": "capacity",                 # 文件名，charts/capacity.svg
      "type": "bar",                    # bar | line
      "title": "累计装机规模",
      "subtitle": "不同统计口径，不可直接比较",
      "unit": "GW",
      "labels": ["2025年底", "2026年6月底", "2026年9月底", "2026年底"],
      "values": [136, 168.3, 181.7, 180],
      "note": "来源：[1][3][23][26]；9月底为据[3][23]计算；年底为会议预计",
      "color": "blue"                   # blue | teal | amber | coral
    }
  ]
}

约定：
  - 单序列；labels 与 values 等长；values 必须是数字（null 画为"无数据"占位）
  - 固定白底 + 深色文字：作为静态图片在 GitHub / 任意 Markdown 阅读器里都清晰
  - 每张图的 note 必须写清来源编号（[n]）与换算/计算说明
"""
import argparse
import html
import json
import math
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

W, H = 720, 420
PAD_L, PAD_R, PAD_T, PAD_B = 64, 28, 78, 100
PLOT_X0, PLOT_X1 = PAD_L, W - PAD_R
PLOT_Y0, PLOT_Y1 = PAD_T, H - PAD_B
FONT = "'Segoe UI', 'Microsoft YaHei', 'PingFang SC', 'Noto Sans SC', Arial, sans-serif"

PALETTE = {
    "blue": ("#3b82f6", "#1d4ed8"),
    "teal": ("#14b8a6", "#0f766e"),
    "amber": ("#f59e0b", "#b45309"),
    "coral": ("#f97316", "#c2410c"),
}
INK, MUTED, GRID, AXIS = "#1f2937", "#6b7280", "#e5e7eb", "#9ca3af"


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def fmt(v) -> str:
    if v is None:
        return "—"
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    if abs(v) < 10:  # 小数值保留最多 4 位（如 0.5413 不截成 0.54）
        return f"{v:.4f}".rstrip("0").rstrip(".")
    return f"{v:.2f}".rstrip("0").rstrip(".")


def nice_max(v: float) -> float:
    if v <= 0:
        return 1.0
    exp = math.floor(math.log10(v))
    base = 10 ** exp
    for m in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if v <= m * base:
            return m * base
    return 10 * base


def nice_min(v: float) -> float:
    """折线图纵轴下限：向下取整到 1-2-5 刻度。"""
    if v <= 0:
        return 0.0
    exp = math.floor(math.log10(v))
    base = 10 ** exp
    for m in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if v <= m * base:
            return max(0.0, (m - 1) * base if m > 1 else 0.0)
    return 0.0


def wrap(text: str, width: int, max_lines: int = 2):
    """按字符数折行（中文按 1 字计），最多 max_lines 行，超出加省略号。"""
    text = str(text)
    lines, cur = [], ""
    for ch in text:
        cur += ch
        if len(cur) >= width:
            lines.append(cur)
            cur = ""
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:-1] + "…"
    return lines


def label_lines(label: str):
    """x 轴标签：≤8 字一行，否则拆两行。"""
    s = str(label)
    if len(s) <= 8:
        return [s]
    mid = (len(s) + 1) // 2
    return [s[:mid], s[mid:]]


def y_ticks(ymin: float, ymax: float, n: int = 4):
    if ymax <= ymin:
        ymax = ymin + 1
    step = (ymax - ymin) / n
    return [ymin + step * i for i in range(n + 1)]


def y_px(v: float, ymin: float, ymax: float) -> float:
    if ymax == ymin:
        return PLOT_Y1
    return PLOT_Y1 - (v - ymin) / (ymax - ymin) * (PLOT_Y1 - PLOT_Y0)


def svg_open(chart: dict):
    title = esc(chart.get("title", ""))
    sub = esc(chart.get("subtitle", ""))
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
           f'aria-label="{title}">']
    out.append(f'<rect x="0" y="0" width="{W}" height="{H}" fill="#ffffff"/>')
    out.append(f'<text x="24" y="32" font-family="{FONT}" font-size="17" font-weight="600" fill="{INK}">{title}</text>')
    if sub:
        out.append(f'<text x="24" y="54" font-family="{FONT}" font-size="12" fill="{MUTED}">{sub}</text>')
    return out


def svg_close(out, chart: dict):
    note = chart.get("note", "")
    if note:
        for i, line in enumerate(wrap(note, 60, 2)):
            out.append(f'<text x="24" y="{H - 34 + i * 16}" font-family="{FONT}" font-size="11" fill="{MUTED}">{esc(line)}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def draw_axes(out, ymin: float, ymax: float, unit: str):
    ticks = y_ticks(ymin, ymax)
    for t in ticks:
        y = y_px(t, ymin, ymax)
        out.append(f'<line x1="{PLOT_X0}" y1="{y:.1f}" x2="{PLOT_X1}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{PLOT_X0 - 8}" y="{y + 4:.1f}" text-anchor="end" font-family="{FONT}" font-size="11" fill="{MUTED}">{esc(fmt(t))}</text>')
    if unit:
        out.append(f'<text x="{PLOT_X0 - 8}" y="{PLOT_Y0 - 10}" text-anchor="end" font-family="{FONT}" font-size="11" fill="{MUTED}">{esc(unit)}</text>')
    out.append(f'<line x1="{PLOT_X0}" y1="{PLOT_Y1}" x2="{PLOT_X1}" y2="{PLOT_Y1}" stroke="{AXIS}" stroke-width="1"/>')


def draw_bar(chart: dict) -> str:
    labels, values = chart.get("labels", []), chart.get("values", [])
    fill, dark = PALETTE.get(chart.get("color", "blue"), PALETTE["blue"])
    nums = [v for v in values if isinstance(v, (int, float))]
    ymax = nice_max(max(nums) if nums else 1)
    ymin = 0.0
    out = svg_open(chart)
    draw_axes(out, ymin, ymax, chart.get("unit", ""))

    n = max(len(values), 1)
    slot = (PLOT_X1 - PLOT_X0) / n
    bw = min(76.0, slot * 0.5)
    for i, v in enumerate(values):
        cx = PLOT_X0 + slot * (i + 0.5)
        if isinstance(v, (int, float)):
            top = y_px(v, ymin, ymax)
            h = max(PLOT_Y1 - top, 0.0)
            out.append(f'<rect x="{cx - bw / 2:.1f}" y="{top:.1f}" width="{bw:.1f}" height="{h:.1f}" rx="3" fill="{fill}"/>')
            out.append(f'<text x="{cx:.1f}" y="{top - 8:.1f}" text-anchor="middle" font-family="{FONT}" font-size="12" '
                       f'font-weight="600" fill="{INK}">{esc(fmt(v))}</text>')
        else:
            out.append(f'<text x="{cx:.1f}" y="{PLOT_Y1 - 10:.1f}" text-anchor="middle" font-family="{FONT}" font-size="12" '
                       f'fill="{MUTED}">无数据</text>')
        for j, line in enumerate(label_lines(labels[i] if i < len(labels) else "")):
            out.append(f'<text x="{cx:.1f}" y="{PLOT_Y1 + 22 + j * 15:.1f}" text-anchor="middle" font-family="{FONT}" '
                       f'font-size="12" fill="{INK}">{esc(line)}</text>')
    return svg_close(out, chart)


def draw_line(chart: dict) -> str:
    labels, values = chart.get("labels", []), chart.get("values", [])
    _, dark = PALETTE.get(chart.get("color", "blue"), PALETTE["blue"])
    nums = [v for v in values if isinstance(v, (int, float))]
    if not nums:
        nums = [0]
    lo, hi = min(nums), max(nums)
    span = (hi - lo) or (abs(hi) or 1)
    ymin = nice_min(lo - span * 0.15)
    ymax = nice_max(hi + span * 0.15)
    out = svg_open(chart)
    draw_axes(out, ymin, ymax, chart.get("unit", ""))

    n = max(len(values), 1)
    slot = (PLOT_X1 - PLOT_X0) / n
    pts = []
    for i, v in enumerate(values):
        cx = PLOT_X0 + slot * (i + 0.5)
        if isinstance(v, (int, float)):
            pts.append((cx, y_px(v, ymin, ymax), v))
    if len(pts) >= 2:
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)
        out.append(f'<polyline points="{path}" fill="none" stroke="{dark}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>')
    for x, y, v in pts:
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#ffffff" stroke="{dark}" stroke-width="2.5"/>')
        out.append(f'<text x="{x:.1f}" y="{y - 12:.1f}" text-anchor="middle" font-family="{FONT}" font-size="12" '
                   f'font-weight="600" fill="{INK}">{esc(fmt(v))}</text>')
    for i in range(n):
        cx = PLOT_X0 + slot * (i + 0.5)
        for j, line in enumerate(label_lines(labels[i] if i < len(labels) else "")):
            out.append(f'<text x="{cx:.1f}" y="{PLOT_Y1 + 22 + j * 15:.1f}" text-anchor="middle" font-family="{FONT}" '
                       f'font-size="12" fill="{INK}">{esc(line)}</text>')
    return svg_close(out, chart)


def validate(chart: dict, idx: int):
    errs = []
    if not chart.get("id"):
        errs.append("缺少 id")
    if chart.get("type") not in ("bar", "line"):
        errs.append(f"type 必须是 bar 或 line，实际 {chart.get('type')!r}")
    labels, values = chart.get("labels"), chart.get("values")
    if not isinstance(labels, list) or not isinstance(values, list):
        errs.append("labels / values 必须是数组")
    elif len(labels) != len(values):
        errs.append(f"labels({len(labels)}) 与 values({len(values)}) 长度不一致")
    else:
        for v in values:
            if v is not None and not isinstance(v, (int, float)):
                errs.append(f"values 含非数字: {v!r}")
                break
    if not chart.get("note"):
        errs.append("缺少 note（必须写来源编号）")
    if not chart.get("title"):
        errs.append("缺少 title")
    return [f"charts[{idx}] ({chart.get('id', '?')}): {e}" for e in errs]


def main():
    p = argparse.ArgumentParser(description="charts.json → SVG 图表")
    p.add_argument("--run", default="", help="运行目录（读取 <run>/charts.json，输出到 <run>/charts/）")
    p.add_argument("--spec", default="", help="charts.json 路径（与 --run 二选一）")
    p.add_argument("--out", default="", help="SVG 输出目录（默认 <run>/charts 或 ./charts）")
    args = p.parse_args()

    if args.run:
        run = Path(args.run)
        spec_path = run / "charts.json"
        out_dir = Path(args.out) if args.out else run / "charts"
    elif args.spec:
        spec_path = Path(args.spec)
        out_dir = Path(args.out) if args.out else spec_path.parent / "charts"
    else:
        raise SystemExit("[错误] 需要 --run 或 --spec")

    if not spec_path.exists():
        raise SystemExit(f"[错误] 找不到 {spec_path}")
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"[错误] charts.json 不是合法 JSON: {e}")

    charts = spec.get("charts", [])
    if not charts:
        raise SystemExit("[错误] charts.json 里没有 charts")

    errors = []
    for i, c in enumerate(charts):
        errors.extend(validate(c, i))
    if errors:
        print("[错误] charts.json 校验失败：")
        for e in errors:
            print("  -", e)
        sys.exit(1)

    out_dir.mkdir(parents=True, exist_ok=True)
    for c in charts:
        svg = draw_bar(c) if c["type"] == "bar" else draw_line(c)
        path = out_dir / f"{c['id']}.svg"
        path.write_text(svg, encoding="utf-8")
        print(f"[ok] {path}  ({c['type']}, {len(c['values'])} 个数据点, {len(svg)} 字节)")
    print(f"[完成] 共 {len(charts)} 张图 → {out_dir}")
    print("报告里用 ![图 N · 标题](charts/<id>.svg) 嵌入")


if __name__ == "__main__":
    main()

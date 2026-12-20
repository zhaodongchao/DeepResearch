#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validate_json.py —— 校验 results/*.json 是否覆盖 fields.yaml 中定义的所有字段

用法：
  python scripts/validate_json.py --fields projects/xxx/fields.yaml --dir projects/xxx/results
  python scripts/validate_json.py --fields projects/xxx/fields.yaml --json projects/xxx/results/A.json
  python scripts/validate_json.py -f fields.yaml -d results --quiet

规则：
  - 必填字段（required: true）全部出现 → 通过（退出码 0）
  - 任一必填字段缺失 → 失败（退出码 1）
  - 可选字段缺失只给警告；额外字段只做提示，不算错
  - 值含 [不确定] 的字段仍算"已覆盖"（字段存在即可），是否采用由报告阶段决定
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.stderr.write("[错误] 缺少 PyYAML，请先执行: pip install pyyaml\n")
    sys.exit(2)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# 分类名双向映射：fields.yaml 的分类可能是中文，JSON 里的 key 可能是英文或中文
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

_SKIP_KEYS = {"_source_file", "uncertain"}


def load_fields_yaml(fields_path: Path):
    with fields_path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    items = []
    for category in data.get("field_categories", []) or []:
        cat_name = category.get("category", "未分类")
        for field in category.get("fields", []) or []:
            items.append((field["name"], cat_name, bool(field.get("required", False))))
    all_fields = {name for name, _, _ in items}
    required_fields = {name for name, _, req in items if req}
    field_categories = {name: cat for name, cat, _ in items}
    return all_fields, required_fields, field_categories


def extract_json_fields(data, category_mapping=None):
    """从 JSON 结果中提取字段名，兼容扁平结构与按分类嵌套结构。"""
    category_mapping = CATEGORY_MAPPING if category_mapping is None else category_mapping
    nested_keys = {k for keys in category_mapping.values() for k in keys}
    fields = set()
    stack = [(data, True)]
    while stack:
        obj, is_category_level = stack.pop()
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in _SKIP_KEYS:
                    continue
                if is_category_level and k in nested_keys:
                    if isinstance(v, dict):
                        stack.append((v, True))
                    continue
                fields.add(k)
        elif isinstance(obj, list):
            stack.extend((item, is_category_level) for item in obj if isinstance(item, dict))
    return fields


def validate_json(json_path: Path, all_fields, required_fields, field_categories):
    with json_path.open(encoding="utf-8") as f:
        data = json.load(f)
    json_fields = extract_json_fields(data)
    covered = all_fields & json_fields
    missing = all_fields - json_fields
    extra = json_fields - all_fields
    missing_required = missing & required_fields
    missing_by_category = defaultdict(list)
    for field in missing:
        missing_by_category[field_categories.get(field, "未知")].append(field)
    return {
        "file": json_path.name,
        "total_defined": len(all_fields),
        "covered": len(covered),
        "missing": len(missing),
        "extra": len(extra),
        "coverage_rate": len(covered) / len(all_fields) * 100 if all_fields else 100,
        "missing_required": sorted(missing_required),
        "missing_optional": sorted(missing - required_fields),
        "missing_by_category": {k: sorted(v) for k, v in missing_by_category.items()},
        "extra_fields": sorted(extra),
        "valid": len(missing_required) == 0,
    }


def print_result(result, verbose=True):
    status = "通过" if result["valid"] else "失败"
    line = "=" * 60
    print(f"\n{line}\n[{status}] {result['file']}\n{line}")
    print(f"覆盖率: {result['coverage_rate']:.1f}% ({result['covered']}/{result['total_defined']})")
    if result["missing_required"]:
        print(f"\n[错误] 缺少必填字段 ({len(result['missing_required'])}):")
        print("\n".join(f"  - {f}" for f in result["missing_required"]))
    if verbose and result["missing_optional"]:
        req = set(result["missing_required"])
        print(f"\n[警告] 缺少可选字段 ({len(result['missing_optional'])}):")
        for cat in sorted(result["missing_by_category"]):
            optional = [f for f in result["missing_by_category"][cat] if f not in req]
            if optional:
                print(f"  [{cat}]: {', '.join(optional)}")
    if verbose and result["extra_fields"]:
        extra = result["extra_fields"]
        print(f"\n[信息] 额外字段 ({len(extra)}): {', '.join(extra[:10])}")
        if len(extra) > 10:
            print(f"  ... 还有 {len(extra) - 10} 个")


def main():
    parser = argparse.ArgumentParser(description="校验 JSON 是否覆盖 fields.yaml 定义的全部字段")
    parser.add_argument("--fields", "-f", type=str, default="fields.yaml", help="fields.yaml 路径")
    parser.add_argument("--json", "-j", type=str, nargs="*", help="要校验的 JSON 文件路径")
    parser.add_argument("--dir", "-d", type=str, default="results", help="JSON 所在目录")
    parser.add_argument("--quiet", "-q", action="store_true", help="仅显示摘要")
    args = parser.parse_args()

    fields_path = Path(args.fields)
    if not fields_path.exists():
        for p in (Path.cwd() / "fields.yaml", Path.cwd().parent / "fields.yaml"):
            if p.exists():
                fields_path = p
                break
    if not fields_path.exists():
        print(f"[错误] 找不到 fields.yaml: {fields_path}")
        sys.exit(1)

    print(f"字段定义文件: {fields_path}")
    all_fields, required_fields, field_categories = load_fields_yaml(fields_path)
    print(f"总字段数: {len(all_fields)} (必填: {len(required_fields)}, 可选: {len(all_fields) - len(required_fields)})")

    if args.json:
        json_files = [Path(p) for p in args.json]
    else:
        d = Path(args.dir)
        json_files = sorted(d.glob("*.json")) if d.exists() else []
    if not json_files:
        print("[警告] 未找到 JSON 文件")
        sys.exit(0)

    results = []
    for json_path in json_files:
        if not json_path.exists():
            print(f"[警告] 文件不存在: {json_path}")
            continue
        try:
            results.append(validate_json(json_path, all_fields, required_fields, field_categories))
        except json.JSONDecodeError as e:
            print(f"[错误] {json_path.name} 不是合法 JSON: {e}")
            results.append({"file": json_path.name, "valid": False, "coverage_rate": 0.0,
                            "covered": 0, "total_defined": len(all_fields), "missing_required": ["<解析失败>"],
                            "missing_optional": [], "extra_fields": [], "missing_by_category": {}})
        print_result(results[-1], verbose=not args.quiet)

    line = "=" * 60
    passed = sum(1 for r in results if r["valid"])
    avg_cov = sum(r["coverage_rate"] for r in results) / len(results) if results else 0
    print(f"\n{line}\n汇总\n{line}")
    print(f"验证通过: {passed}/{len(results)}")
    print(f"平均覆盖率: {avg_cov:.1f}%")
    if passed < len(results):
        sys.exit(1)


if __name__ == "__main__":
    main()

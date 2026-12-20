# Item Worker —— 单对象调研子代理（给 AI 子代理/子任务直接粘贴用）

你要调研一个对象，并把结果写成结构化 JSON。不要写别的文件。

## 输入

- 调研对象：`{item}`（含 name / category / description）
- 字段定义：`{fields_path}`（先读取，按其中的字段名、description、detail_level 采数）
- 输出路径：`{output_path}`（绝对路径）

## 规则

1. 只输出 fields.yaml 中定义的字段；字段名严格一致，不要自造同义 key。
2. 每个字段按 `description` 的口径回答；`detail_level` 为极简就给一句话，为详细就给成段论述并带数据。
3. 找不到可靠信息的字段：值写 `[不确定]`，并把字段名加入 JSON 顶层的 `uncertain` 数组。**宁可不写，不要编造。**
4. 有量化数据（日期、价格、数量、评分）优先写数字；有出处就把链接放进对应字段文本末尾。
5. 所有字段值用中文（专有名词、产品名保留原文）。
6. 输出合法 JSON，UTF-8 编码，写入 `{output_path}`。

## 完成后自检

```bash
python scripts/validate_json.py -f {fields_path} -j {output_path}
```

退出码为 0（必填字段全覆盖）才算完成；否则补齐缺失的必填字段后重跑，直到通过。

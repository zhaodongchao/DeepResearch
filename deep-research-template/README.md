# Deep Research 可执行模板包

把《DeepResearch工作原理与工作流详解.md》第 6 章的蓝图落成了**能直接运行**的模板：

- **场景 A｜开放式问题**：一条命令跑完「规划 → 检索 → 抽证据 → 反思缺口 → 循环 → 成稿 → 引用校验」；
- **场景 B｜对象 × 字段**：对应内置 `deep-research` 技能的"填表式"调研，带字段校验与报告生成；
- 全部脚本**只用 Python 标准库**（除校验/报告脚本需要 PyYAML），无框架依赖。

> 示例项目里的 Dify / Coze / n8n 数据是**示例数据，未核实**，仅用于演示格式，不要当事实引用。

---

## 30 秒上手（离线，不需要任何 key）

```bash
cd deep-research-template

# 场景 A：跑一遍多轮研究流程（离线演示，不调模型、不联网）
python scripts/run_research.py --question "AI Agent 工作流产品的现状与竞争格局" --out examples/demo-open-research --demo
# 看结果
cat examples/demo-open-research/report.md

# 场景 B：校验示例项目 + 生成报告
python scripts/validate_json.py -f examples/ai-agent-products/fields.yaml -d examples/ai-agent-products/results
python scripts/generate_report.py --topic-dir examples/ai-agent-products
```

两条命令都已实际跑通，产物见 `examples/`。

---

## 目录结构

```
deep-research-template/
├── README.md                      ← 本文件
├── template/
│   ├── outline.yaml               ← 调研对象 + 执行配置 模板（带注释）
│   └── fields.yaml                ← 字段定义 模板（带注释）
├── prompts/
│   ├── planner.md                 ← 规划师：拆子问题 + 查询词 + 大纲
│   ├── searcher.md                ← 证据抽取员：从片段抽可引用事实
│   ├── critic.md                  ← 审稿人：判断证据够不够、缺口在哪
│   ├── writer.md                  ← 撰写人：按大纲写带 [n] 引用的报告
│   └── item_worker.md             ← 单对象调研子代理（场景 B 用，可直接粘贴给 AI）
├── scripts/
│   ├── run_research.py            ← 场景 A：多轮循环执行器（--demo 可离线跑）
│   ├── init_topic.py              ← 场景 B：从模板创建项目目录
│   ├── validate_json.py           ← 字段覆盖校验（必填缺失 → 退出码 1）
│   └── generate_report.py         ← 通用报告生成器（results/*.json → report.md）
└── examples/
    ├── demo-open-research/        ← 场景 A 演示产物（plan/sources/notes/run_log/report）
    └── ai-agent-products/         ← 场景 B 示例项目（outline/fields/results/report）
```

---

## 场景 A：开放式问题多轮研究

```mermaid
flowchart TD
    Q["--question 研究问题"] --> P["Planner<br/>子问题 + 查询词 + 大纲"]
    P --> S["搜索<br/>Tavily（可替换）"]
    S --> E["Searcher<br/>按片段抽事实 + 绑定来源编号"]
    E --> C{"Critic<br/>覆盖够吗？来源多样吗？矛盾吗？"}
    C -- "gaps：带查询词" --> S
    C -- "ready" --> W["Writer<br/>按大纲写 + [n] 引用"]
    W --> V["引用校验<br/>无效编号告警 + 追加参考来源"]
    V --> R["report.md + plan/sources/notes/run_log"]
```

### 真实运行

```bash
# Windows Git Bash / macOS / Linux
export OPENAI_API_KEY="sk-..."
export TAVILY_API_KEY="tvly-..."
# 可选：
export OPENAI_BASE_URL="https://api.openai.com/v1"   # 任何 OpenAI 兼容接口
export OPENAI_MODEL="gpt-4o-mini"

python scripts/run_research.py \
  --question "2026 年国内储能行业的竞争格局与主要玩家" \
  --out research-output/ess-storage \
  --rounds 3 --max-queries 18
```

PowerShell：

```powershell
$env:OPENAI_API_KEY="sk-..."; $env:TAVILY_API_KEY="tvly-..."
python scripts/run_research.py --question "..." --out research-output/ess-storage
```

### 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--question` | 必填 | 开放式问题，一到两句话，给范围/时间/地域更好 |
| `--out` | 必填 | 输出目录 |
| `--rounds` | 3 | 最多几轮"检索→反思"；Critic 说 ready 会提前结束 |
| `--max-queries` | 18 | 总查询次数预算，硬上限 |
| `--queries-per-subq` | 2 | 首轮每个子问题最多用几个查询词 |
| `--results-per-query` | 4 | 每个查询取几条结果 |
| `--model` | 环境变量 | 覆盖 `OPENAI_MODEL` |
| `--demo` | 关 | 离线演示：合成数据、不联网、不调模型 |

### 输出文件

| 文件 | 内容 |
|---|---|
| `plan.json` | 标题、子问题、查询词、章节大纲 |
| `sources.json` | 去重后的来源（id / title / url / content） |
| `notes.json` | 抽取的事实（qid / claim / source / confidence / as_of） |
| `run_log.json` | 每轮查询、新增来源与事实数、Critic 结论、引用校验统计、耗时 |
| `report.md` | 终稿：`# 标题` + 正文（含 `[n]`）+ `## 参考来源` |

### 换模型 / 换搜索源

- **换模型**：改 `OPENAI_BASE_URL` + `OPENAI_MODEL` 即可，任何 OpenAI 兼容 `/chat/completions` 的服务都行；
- **换搜索**：只改 `run_research.py` 里的 `web_search()` 函数（返回 `[{title,url,content}]` 即可），比如换成 Serper、Bing、自建爬虫；
- **改行为**：改 `prompts/*.md`。四个角色互相独立，改一个不影响其他。

### 成本与预期

- 一次真实运行 = 1 次规划 + 每个子问题 1–2 次抽取 + 每轮 1 次 Critic + 1 次写作，通常 10–25 次模型调用；
- 证据抽取用的是片段（每条截断 1500 字符），所以比"产品级"省 token，但深度也浅——**它是可跑通、可改造的骨架，不是开箱即用的产品**；
- 想更深：把 `results_per_query` 调大、在 `web_search` 里接网页正文抓取、给 Writer 增加"重写/自检"回合。

---

## 场景 B：对象 × 字段调研（对应内置 deep-research 技能）

适合"多个对象 × 同一套字段"的横向对比：竞品分析、选型对比、benchmark 汇总。

### 四步

```bash
# 1) 从模板建项目
python scripts/init_topic.py --topic "AI Agent 工作流产品" --slug ai-agent-products --out projects
#    → 得到 projects/ai-agent-products/{outline.yaml, fields.yaml, results/}

# 2) 编辑 outline.yaml（对象列表）和 fields.yaml（字段、required、detail_level）

# 3) 让 AI 子代理按 prompts/item_worker.md 逐项调研，每个对象写一个 results/<name>.json
#    也可以用内置技能：/research → /research-deep

# 4) 校验 + 出报告
python scripts/validate_json.py -f projects/ai-agent-products/fields.yaml -d projects/ai-agent-products/results
python scripts/generate_report.py --topic-dir projects/ai-agent-products \
  --summary-fields release_date,pricing
```

### 委派 prompt（复制给 AI 子代理即可）

```text
读取 prompts/item_worker.md，按其中的规则调研下面这个对象，并写出 JSON：

- 调研对象：{"name": "Dify", "category": "开源平台", "description": "开源 LLM 应用与工作流编排平台"}
- 字段定义：<绝对路径>/projects/ai-agent-products/fields.yaml
- 输出路径：<绝对路径>/projects/ai-agent-products/results/Dify.json

完成后运行校验脚本，直到退出码为 0。
```

### 报告生成器行为

- 兼容扁平 JSON 与按分类嵌套 JSON（`basic_info` / `商业信息` 等自动识别）；
- 跳过三类值：含 `[不确定]`、字段名在 `uncertain` 数组里、空值；
- 目录带锚点链接 + 摘要字段（`--summary-fields` 指定，留空自动挑短字段）；
- 未在 fields.yaml 定义的字段归入「其他信息」；
- 缺结果的对象会在报告头部提示，不会静默丢。

### 校验规则

- 必填字段（`required: true`）全部出现 → 退出码 0；
- 任一必填缺失 → 退出码 1，并列出缺失字段；
- 值含 `[不确定]` 仍算"已覆盖"（字段存在即可），是否采用由报告阶段决定。

---

## 两个场景怎么选

| | 场景 A（开放式） | 场景 B（对象 × 字段） |
|---|---|---|
| 输入 | 一个问题 | 一组对象 + 一套字段 |
| 循环 | 多轮，Critic 驱动 | 单轮，按对象并行 |
| 输出 | 一篇带引用的报告 | 结构化 JSON + 横向对比报告 |
| 可复现 | 较弱（路径依赖） | 强（同一批数据重跑结果一致） |
| 成本 | 中（10–25 次调用） | 低（每对象 1 次） |
| 适合 | 尽调、综述、趋势判断 | 竞品对比、选型、benchmark |

两者可以接力：先用场景 A 把问题摸清，再用场景 B 做横向表格。

---

## 改造成自己的

| 想改什么 | 改哪里 |
|---|---|
| 规划粒度、查询词风格、大纲结构 | `prompts/planner.md` |
| 证据标准（置信度、来源偏好） | `prompts/searcher.md` |
| 停止条件、补搜策略 | `prompts/critic.md` |
| 报告语气、章节、引用格式 | `prompts/writer.md` |
| 子问题数、预算、并发 | `run_research.py` 参数或 `plan_research` |
| 搜索源 | `run_research.py` 的 `web_search()` |
| 字段与报告版式 | `template/fields.yaml`、`generate_report.py` |
| 加人工确认环节 | 在 `run_research.py` 的规划后 / 每轮后加 `input()` 确认 |

---

## 常见问题

**Q：没有 OpenAI / Tavily 的 key 能用吗？**
A：加 `--demo` 可以离线跑通全流程，验证你的改动是否破坏管线；真实结论必须配 key 重跑。

**Q：能直接用 Claude、Gemini、DeepSeek、通义吗？**
A：只要服务提供 OpenAI 兼容的 `/chat/completions`，把 `OPENAI_BASE_URL` 和 `OPENAI_MODEL` 指过去即可。不支持 `response_format` 的接口，脚本会自动去掉该参数重试一次。

**Q：为什么只有 3 轮？**
A：默认 `--rounds 3`，Critic 认为 ready 会提前停。开放问题可以调到 4–5 轮，但每轮都会增加 token 消耗。

**Q：为什么报告里有些来源没被引用？**
A：`run_log.json` 的 `citations.cited_sources` 会显示被引用数/总数；未被引用的来源说明证据没被 Writer 用到，属于正常现象。无效引用编号（超出范围）会在日志里告警，不会写进参考来源。

**Q：场景 B 的 JSON 必须按分类嵌套吗？**
A：不必。扁平结构（字段直接在顶层）和嵌套结构都支持，脚本会先查顶层再查分类子 dict。

**Q：和内置 deep-research 技能是什么关系？**
A：场景 B 是它的**独立可移植版**：同样的数据契约（outline / fields / results / report），但把 `validate_json.py` 的硬编码路径改成了命令行参数，把"让模型生成报告脚本"换成了通用的 `generate_report.py`。内置技能的 `~/.claude/...` 路径问题在这里不存在。

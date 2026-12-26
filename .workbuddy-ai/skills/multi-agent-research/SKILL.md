---
name: multi-agent-research
description: "多智能体 Deep Research：Lead 规划 → 并行 Researcher 取证 → Critic 找缺口 → 补搜循环 → Writer 成稿 → 引用校验。触发词：多智能体研究、multi-agent research、深度调研、/mar"
user-invocable: true
version: 1.0.0
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, WebSearch, Agent, TaskCreate, TaskUpdate, TaskList, AskUserQuestion
---

# Multi-Agent Research —— 多智能体深度研究

把研究拆成**一个主控 + 三类子代理**，主控只做「拆、派、合」，子代理各自在独立上下文里干活，结果全部落盘。
核心思想来自 Anthropic Research 的 orchestrator-worker 模式，并补上 Critic 缺口循环与确定性的引用校验。

## 何时用 / 不用

| 适合 | 不适合 |
|---|---|
| 开放式问题、需要多路并行取证（行业格局、技术选型、竞品、政策梳理） | 单一事实查询（直接搜更快） |
| 需要一份带引用、可核对的报告 | 强依赖、必须串行推理的任务 |
| 想看到研究过程与缺口判断 | 预算极紧（多代理 token 约为普通对话 10–15 倍） |

## 角色与文件

```
multi-agent-research/
├── SKILL.md                 ← 本文件（Lead 的 SOP）
├── roles/
│   ├── researcher.md        ← 并行研究员：一个子问题 → 一个 notes/qN.json
│   ├── critic.md            ← 审稿人：判断证据够不够、缺口与矛盾
│   ├── critic_redteam.md    ← 红队审稿人：攻击结论、找反例与遗漏（可选）
│   ├── fact_checker.md      ← 事实核查员：打开原文核对关键数字（可选，推荐）
│   ├── analyst.md           ← 定量分析员：facts.json → 4 张对比表（可选，收尾轮）
│   ├── judge.md             ← 裁判：核对红队/核查意见是否落实并裁决争议（可选，收尾轮）
│   └── writer.md            ← 撰写人：只读文件 → report.md
├── scripts/
│   ├── merge_notes.py       ← 合并 notes → sources.json + facts.json，输出覆盖表
│   ├── check_citations.py   ← 校验 [n] 引用、可选重写「参考来源」
│   └── make_charts.py       ← charts.json → SVG 图表（bar / line，零依赖）
└── templates/
    ├── plan.example.json    ← 研究计划示例
    └── note.example.json    ← 研究员输出示例
```

**运行目录**（每轮研究一个，放在工作区任意位置）：

```
<run_dir>/
├── plan.json            主控产出：子问题、查询词、大纲、预算
├── notes/q1.json …      各 Researcher 产出（一子问题一文件）
├── sources.json         合并去重后的来源表（id / title / url）
├── facts.json           带来源编号的事实清单
├── critique_r1.json     各轮 Critic 结论
├── report.md            终稿
├── citation_report.json 引用校验结果
└── run_log.md           过程记录（谁做了什么、用了多少查询）
```

## 流程（7 步）

### Step 0 · 定题（可选，10 秒）
问题模糊时用 AskUserQuestion 问清：范围/时间/地域/用途，以及「快速版（2 轮内）还是完整版（最多 3 轮）」。清楚就直接进 Step 1。

### Step 1 · Lead 规划 → `plan.json`
主控自己写（不派代理）：3–6 个子问题（尽量正交）+ 每个 2–4 个查询词（先宽后窄）+ 3–5 个章节标题 + 预算。
格式见 `templates/plan.example.json`。写完建 `notes/` 目录。

### Step 2 · 并行派发 Researcher（第一批）
**每个子问题一个子代理，同一条消息里并行发出**（一次 3–5 个）。每个子代理的 prompt 由三部分组成：

```
[角色文件全文] roles/researcher.md
[本次任务] 子问题编号=q1；子问题=……；建议查询词=……；查询上限=6；
           输出文件=<run_dir>/notes/q1.json
[纪律] 只写文件，不回传正文；完成后只回：文件路径 + 3 行摘要
```

- 用通用子代理（general-purpose / Task）即可；若你的 CodeBuddy 支持自定义子代理，可把 `roles/researcher.md` 直接注册成子代理，省去贴角色文件。
- 用 TaskCreate 建一条进度项，名字带 qid，方便看进度。
- 子代理失败/超时：重试 1 次；仍失败就在 `notes/qN.json` 写 `{"sub_question_id":"qN","facts":[],"notes":"worker failed"}`，交给 Critic 决定是否补派，**不要整体重跑**。

### Step 3 · 合并与覆盖检查
```bash
python <skill>/scripts/merge_notes.py --run <run_dir>
```
产出 `sources.json`、`facts.json`，并打印每个子问题的事实数、独立来源数、置信度分布。退出码 1 表示有子问题事实不足（<2 条），正好作为是否需要 Critic 补搜的信号。

### Step 4 · Critic 找缺口 → `critique_rN.json`
派一个 Critic 子代理（不需要搜索工具，只读文件），prompt = `roles/critic.md` 全文 + 输入路径（plan.json、facts.json、sources.json、notes/）+ 输出路径 `critique_r1.json` + 当前轮次。

- `ready: true` → 进 Step 5。
- `ready: false` → 只对 `gaps` 里的子问题补派 Researcher（带 Critic 给的 queries），写回对应的 `notes/qN.json`（追加 facts，不覆盖原有事实）；然后 `merge_notes.py` 重跑、Critic 再判一次。
- **停止条件**（任一满足即停）：Critic ready / 轮次达到上限（默认 2 轮补搜）/ 查询预算用尽 / 连续一轮没有新增事实。
- 预算：总查询数默认 ≤ 24；每轮把已用查询数记进 `run_log.md`。

**红队复审（可选，第二轮推荐）**：当用户要求"挑战结论/红队/再审一遍"，或第一轮过于顺利（Critic 首轮就 ready）时，把 Critic 换成红队版：`roles/critic_redteam.md` → 输出 `critique_redteam_r2.json`（attacks + gaps）。红队只接受**能靠一次搜索裁决**的 gaps，最多 3 项；主控按剩余预算取 1–3 项补派 Researcher。

**多轮文件命名**：补搜笔记写成 `notes/r2_<qid>.json`（`r2_` 前缀让文件名排在 `q3.json` 之后），保证已有 `fid` 稳定；`merge_notes.py` 默认**沿用已有 `sources.json` 的来源编号**，新来源从 max(id)+1 开始，旧报告的 `[n]` 不会漂移（`--fresh` 可强制重排）。

### Step 4.5 · 事实核查（可选，推荐）→ `fact_check.json`
派一个 Fact Checker 子代理（`roles/fact_checker.md`），给它 `facts.json`、`sources.json` 和 8–12 个待核查 `fid`：
- 优先挑：`low`/`medium` 置信度、来源是自媒体/转载、被正文用作主结论依据的 `high` 事实；
- 它逐条 WebFetch 打开 `source_url`，输出 `supported / partial / unsupported / unreachable` + 原文摘句；
- `partial` / `unsupported` 的结论必须交给 Writer 修订（降级表述、改数字或删除），`severity: high` 的必须先处理再成稿；
- 子代理偶尔写出非法 JSON（如漏了 `"fid":`），主控先 `json.load` 校验，修复或重派，不要直接吞掉。

### Step 4.6 · Analyst 定量分析（可选，收尾轮）→ `analysis.md` + `charts.json`
当报告需要对比表或图表（份额、价格、盈利、装机口径），派 Analyst（`roles/analyst.md`），给它 `plan.json`、`facts.json`、`sources.json`：
- 产出 4 张表 + 3–5 条要点，每个数字带 `[n]`，**不写正文、不引入 facts 之外的数据**；
- 口径不同必须分列（能源局 vs CNESA、SNE vs InfoLink），矛盾数据两行都保留；
- 换算/计算要在单元格注明"（换算）""据 [n][m] 计算"；Writer 原样搬运表格，不自己重算；
- 同时产出 `charts.json`（2–4 张图：`bar` 离散对比 / `line` 时间走势），**Analyst 不写 SVG**，由主控运行：
  ```bash
  python <skill>/scripts/make_charts.py --run <run_dir>   # → <run_dir>/charts/<id>.svg
  ```
  脚本校验 labels/values 等长、values 为数字、note 含来源；不合法直接退出码 1；
- Writer 在对应表后嵌入 `![图 N · 标题](charts/<id>.svg)` 并加一行图注（含来源编号），**不修改 SVG、不自己画图**。

### Step 4.7 · Judge 裁决（可选，红队之后）→ `judge_rN.json`
派 Judge（`roles/judge.md`），给它 `critique_redteam_r2.json`、`fact_check.json`、修订版报告、`plan.json`：
- 逐条判红队 attacks 与 fact_check 的落实状态：`resolved / partially_resolved / not_addressed`，每条必须附**报告原文摘句**作 evidence；
- 对争议点给出 `ruling` + `suggested_wording`（可直接写进报告的措辞）；
- `ready_for_final: true` 的条件：所有 `high` 攻击 resolved 且所有 `partial/unsupported` 核查已处理；
- Judge 不搜索、不写报告，只裁决；`remaining_issues` 由主控写入 Writer 的「局限」或触发补搜。

### Step 5 · Writer 成稿 → `report.md`
派 Writer 子代理，prompt = `roles/writer.md` 全文 + 输入（plan.json、facts.json、sources.json，必要时 critique） + 输出 `<run_dir>/report.md`。
Writer **只看文件**，看不到搜索过程，这是刻意的上下文隔离。

### Step 6 · 引用校验（确定性，不靠模型）
```bash
python <skill>/scripts/check_citations.py --run <run_dir> --fix
```
- 校验正文 `[n]` 是否都在 `sources.json` 编号范围内；统计被引用/未引用来源；`--fix` 用引用到的来源重写 `## 参考来源`。
- 退出码 1（有无效编号）→ 把 `citation_report.json` 里的 invalid 列表交给 Writer 修一轮，最多 1 次。
- 可选抽查：随机挑 3 条 `confidence: high` 的事实，打开 `source_url` 核对数字是否一致。

### Step 7 · 交付
向用户汇报（≤10 行）：报告路径、覆盖了哪些子问题、来源数/事实数、Critic 的遗留缺口、无效引用数。
不要复述报告全文。若用户要归档，再提交到仓库。

## 硬约束（每条都有踩坑来源）

1. **主控不亲自搜**：主控只读 `facts.json` / `critique`，网页正文只在子代理上下文里出现。
2. **子代理不回传长文**：只回「文件路径 + ≤3 行摘要」；否则主上下文会被网页内容淹没。
3. **一个子问题一个文件**：`notes/qN.json`，互不覆盖，天然支持并行与断点续传。
4. **派发四要素齐全**：目标、输出格式（schema）、来源与工具指引、边界（不做什么）。缺一样就会出现重复搜索或漏查。
5. **数量按复杂度缩放**：简单问题 1 个子问题 1 个代理即可，不要为凑数硬拆。
6. **事实必须带 URL**：没有 `source_url` 的 claim 在合并阶段直接丢弃。
7. **不确定显式标注**：`uncertain` 数组 + `confidence`；矛盾的事实两条都留。
8. **停止条件先写死**：轮次、查询预算、无新事实三条任一触发即停，避免无尽搜索。
9. **修订而非重写**：第二轮让 Writer 在 `report_v1.md` 基础上改，逐条落实红队 attacks 与 fact_check 结论；旧版归档为 `report_v1.md`。
10. **引用编号跨轮稳定**：补搜文件用 `r2_` 前缀 + `merge_notes.py` 默认沿用已有来源编号，否则旧报告 `[n]` 会全部错位。
11. **红队 gaps 必须可搜索裁决**：红队容易提"需要访谈/内部数据"的缺口，prompt 里要明确拒绝这类；预算有限时按 severity 取前 1–3 项。
12. **表格交给 Analyst、措辞交给 Judge**：Writer 不自己算数、不自己裁争议；表格原样搬运，裁决措辞照改（可微调不改意）。
13. **每轮归档**：`report_v1.md`、`report_v2.md`……最新版覆盖 `report.md`；Judge 核对时读的是上一版归档文件。
14. **图表规格与渲染分离**：Analyst 只写 `charts.json`（2–4 张，`bar` / `line`），主控运行 `make_charts.py --run <run_dir>` 生成 SVG；Writer 只嵌入 `![图 N · 标题](charts/<id>.svg)` + 图注，不改图、不算数；每张图必须带 `subtitle` 与 `note`（含 `[n]` 与口径/换算说明）。

## 改造点

| 想改什么 | 改哪里 |
|---|---|
| 子问题怎么拆、查询词风格 | Step 1 的规划提示（主控自己） |
| 取证标准、事实数量、来源偏好 | `roles/researcher.md` |
| 判定 ready 的标准、补搜策略 | `roles/critic.md` |
| 红队攻击角度、gaps 上限 | `roles/critic_redteam.md` |
| 事实核查范围、判定口径 | `roles/fact_checker.md` |
| 表格样式、换算/计算规则 | `roles/analyst.md` |
| 图表类型、配色、尺寸 | `scripts/make_charts.py`（`PALETTE`、`W/H`、`draw_bar` / `draw_line`） |
| 落实判定标准、裁决规则 | `roles/judge.md` |
| 报告结构、语气、引用格式 | `roles/writer.md` |
| 覆盖门槛、事实不足阈值 | `scripts/merge_notes.py --min-facts` |
| 引用规则、参考来源格式 | `scripts/check_citations.py` |
| 并行数 / 轮次 / 查询预算 | SKILL.md Step 2、Step 4 |

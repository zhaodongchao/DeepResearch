# Multi-Agent Research —— CodeBuddy 多智能体 Deep Research 方案与实战

一套可直接装进 CodeBuddy / WorkBuddy 的多智能体研究 skill：**Lead 规划 → 并行 Researcher 取证 → Critic 找缺口 → 补搜循环 → Writer 成稿 → 引用校验**。
本目录同时是一份方案说明和一次真实运行的样例（`demo-run/ess-storage-2026/`，2026-12-20 实跑）。

---

## 一、为什么用多智能体

单智能体做深研的三个硬伤：网页正文把主上下文淹没、只能串行、缺少独立视角的质疑。
多智能体把三件事分开解决：**广度并行化、上下文隔离、判断独立化**。

参考量级（Anthropic 2025-06 公开数据）：多智能体比单智能体在内部研究评测上高 **90.2%**，代价是约 **15×** 普通对话 token；在 BrowseComp 上 token 用量单独解释 **80%** 的性能方差。所以它只适合"任务价值足够高"的开放式研究。

---

## 二、五种可选方案

| # | 方案 | 拓扑 | 适合 | 成本 | 主要风险 |
|---|---|---|---|---|---|
| 1 | **主控 + 并行研究员**（Orchestrator-Worker） | Lead 拆题 → N 个 Researcher 并行 → Lead 汇总 | 对象/维度清晰的横向调研；速度快 | 中 | 没有反思环节，漏了就是漏了 |
| 2 | **主控 + 研究员 + Critic 循环**（本 skill 采用） | 在 1 之上加独立 Critic 判缺口 → 补搜 ≤N 轮 | 开放问题、需要自我纠偏 | 中高（多 1 角色 + 1–2 轮） | Critic 太严会烧预算，需写死停止条件 |
| 3 | **流水线多角色**（Pipeline） | Planner → Researcher → Analyst → Writer → Citation Checker 依次交接 | 流程稳定、需要审计的定期报告 | 中 | 迭代弱，上游错误会一路传导 |
| 4 | **多路并行 + 综合**（Ensemble / Research-Synthesis） | 同一问题派 N 个独立小组，各出报告，再派综合者合并 | 高风险、争议大、要覆盖多种观点 | 最高（≈N 倍） | 重复劳动；综合者上下文压力大 |
| 5 | **红蓝对抗**（Red-Blue） | Critic 扮演反方专门攻击结论 | 尽调、投决、争议性判断 | 高 | 容易发散，必须设裁判与轮次上限 |

**推荐**：`方案 2 + 3`——本 skill 的骨架。需要更强对抗时，把 Step 4 的 Critic 换成红方（prompt 里明确"你的任务是推翻现有结论"），并在 Writer 前加一个裁判角色。
**内置 `deep-research` 技能**≈ 方案 1（对象×字段、单轮并行、无 Critic 循环）；本 skill 是它的"加 Critic 的升级版"，且不再依赖 `~/.claude` 硬编码路径。

### CodeBuddy 里的落地映射

| 方案里的概念 | CodeBuddy 机制 | 说明 |
|---|---|---|
| 流程编排 | **Skill**（`SKILL.md`） | 主对话加载后按 SOP 执行；可 `/命令` 触发 |
| 子代理角色 | **Agent / Task 通用子代理** + `roles/*.md` | 把角色文件全文贴进派发 prompt；若版本支持自定义 subagent，可直接注册 `roles/*.md` |
| 共享状态 | **文件系统** | `plan.json` / `notes/qN.json` / `facts.json` / `report.md`；天然支持并行、断点续传、审计 |
| 进度可视化 | TaskCreate / TaskList | 每个子问题一条进度项 |
| 人工闸门 | AskUserQuestion | 定题、是否继续下一轮、是否归档 |
| 确定性校验 | 脚本（标准库） | 合并去重、覆盖表、引用校验——不交给模型 |

---

## 三、角色与职责

| 角色 | 输入 | 输出 | 硬约束 |
|---|---|---|---|
| Lead（主对话） | 用户问题 | `plan.json`、派发、汇总 | 不亲自搜；只读 `facts.json` 与 critique |
| Researcher ×N（并行） | 1 个子问题 + 查询词 + 查询上限 | `notes/qN.json` | 4–8 条带 URL 的事实；不回传正文；≤6 次搜索 |
| Critic | plan / facts / sources / notes | `critique_rN.json` | 只读文件；按 6 条标准判 ready；给缺口查询词 |
| Writer | plan / facts / sources / critique | `report.md` | 只用 facts 里的事实；每个论断带 `[n]`；不写参考来源 |
| 脚本 | 文件 | `sources.json` / `facts.json` / `citation_report.json` | 丢弃无 URL 事实；校验无效引用 |

设计要点：**上下文隔离**（Writer 看不到搜索过程）、**一个子问题一个文件**（互不覆盖）、**停止条件先写死**（ready / 轮次 / 预算 / 无新事实，任一触发即停）、**引用可验证**（脚本校验，不靠模型自觉）。

---

## 四、安装与使用

```bash
# 项目级安装（只对当前工作区生效）
cp -r multi-agent-research "<workspace>/.workbuddy-ai/skills/"

# 或用户级安装（所有项目可用）
cp -r multi-agent-research ~/.workbuddy-ai/skills/
```

装好后在对话里说：**"用多智能体做一次深度调研：<你的问题>"**（或 `/mar <问题>`），主对话会按 `SKILL.md` 的 7 步执行。

手动跑校验脚本：

```bash
cd multi-agent-research
python scripts/merge_notes.py --run <run_dir>              # 合并 + 覆盖表，事实不足退出码 1
python scripts/check_citations.py --run <run_dir> --fix    # 引用校验 + 重写参考来源
```

运行目录约定：

```
<run_dir>/
├── plan.json            # 子问题、查询词、大纲、预算
├── notes/q1.json …      # 每个 Researcher 一份
├── sources.json         # 去重编号的来源表
├── facts.json           # 带来源编号的事实清单
├── critique_r1.json     # 审稿结论
├── report.md            # 终稿
├── citation_report.json # 引用校验结果
└── run_log.md           # 过程记录
```

---

## 五、实战样例：2026 年中国新型储能行业竞争格局

**实跑日期**：2026-12-20 ｜ **总耗时**：约 2 分 30 秒 ｜ **产物**：`demo-run/ess-storage-2026/`

### 过程

| 步骤 | 执行者 | 结果 |
|---|---|---|
| 规划 | Lead | 3 个子问题（装机与市场结构 / 主要玩家与份额 / 政策价格与风险），预算 24 次查询、2 轮 |
| 并行取证 | researcher-1 / 2 / 3 | 3 个 Agent 同一条消息并行发出，各 6 次查询：13 / 8 / 9 条事实 |
| 合并 | `merge_notes.py` | 30 条事实、22 个去重来源、0 条丢弃，覆盖表全部 OK |
| 审稿 | critic-1 | `ready: true`，0 阻断缺口；标出 4 处口径差异、5 个低可信来源 → 不触发补搜 |
| 成稿 | writer-1 | 约 2550 字、42 处引用，4 项矛盾全部并列呈现 |
| 引用校验 | `check_citations.py --fix` | 22/22 来源被引用、0 无效编号，通过 |

### 报告结论（三条）

1. **装机口径三家并存**：能源局口径 2025 年底累计 1.36 亿千瓦 / 3.51 亿千瓦时，CNESA 白皮书口径突破 100GW，CNESA DataLink 显示 2026 年 6 月底 168.3GW——口径不自洽，报告并列呈现并说明倾向。
2. **电芯"一超二强"**：宁德时代稳居第一；第二、三名在亿纬锂能与海辰储能之间随统计机构与周期互换（差距约 4GWh，属同一量级）。
3. **"价格战结束"不成立**：半年度加权均价同比上涨（2h +8.3%、4h +21.1%），但月度与集采最低价仍贴近 0.50 元/Wh，判断为"结构性涨价、局部探底"。

### 这次运行暴露的局限（也是下一步改造点）

- 三个研究员都打满 6 次查询上限，没有余量做交叉核验；
- q3 的关税税率、月度价格等来自百家号/搜狐转载，来源 21 为单一自媒体测算（low）——Critic 标出、Writer 已降级表述，但**没有专门的事实核查角色**去打开 URL 核对；
- 集成商分企业份额、单 Wh 盈利等数据缺失，属于公开信息缺口；
- 因为 Critic 首轮就判 ready，第 2 轮补搜没有触发，循环的"补搜路径"尚未在实战中验证（可用 `--min-facts 4` 或收紧 Critic 标准来触发）。

### 复现

```bash
cd multi-agent-research
python scripts/merge_notes.py --run demo-run/ess-storage-2026
python scripts/check_citations.py --run demo-run/ess-storage-2026 --fix
```

---

## 六、改造与扩展

| 想加什么 | 怎么做 |
|---|---|
| 事实核查角色 | 新增 `roles/fact_checker.md`：随机抽 3 条 `high` 事实，打开 `source_url` 核对数字，输出 `fact_check.json`；不通过则回退给 Writer 改 |
| 定量分析 | 新增 `roles/analyst.md`：读 `facts.json`，产出对比表/份额测算，Writer 引用表格而非自己算 |
| 强制至少一轮补搜 | Critic 标准加一条"首轮必须至少给 1 个缺口"；或 `merge_notes.py --min-facts 4` |
| 红蓝对抗 | 把 Critic 的 prompt 换成"你是反方，任务是推翻现有结论"，并设轮次上限 1 |
| 省成本 | Researcher 换轻量模型；并行数 3 → 2；查询上限 6 → 4 |
| 接专业数据源 | 子代理接入 MCP / 连接器（金融数据、专利、学术库），并在 researcher 的来源优先级里加一条 |
| 输出成稿格式 | Writer 之后加一个格式化步骤：转 Word / PPT / 飞书文档 |

---

## 七、常见坑

1. **主控亲自搜**：网页正文直接灌进主上下文，后面派发和汇总都会被淹没。主控只读 `facts.json`。
2. **子代理回传全文**：同样的问题。派发 prompt 必须写明"只回文件路径 + 3 行摘要"。
3. **委派太简略**：只给"研究一下储能"→ 子代理重复搜同一方向。四要素（目标 / 输出格式 / 来源指引 / 边界）一个都不能少。
4. **没有停止条件**：Critic 每次都能挑出毛病，预算烧光。轮次、查询数、无新事实三条先写死。
5. **事实不带 URL**：合并时无法去重、无法校验、无法追溯。没有 `source_url` 的 claim 直接丢弃。
6. **让模型自己写参考来源**：编号容易错位。交给脚本按实际引用重写。
7. **把口径差异当矛盾**：不同机构的统计差异应并列呈现，不要强行二选一，也不要因此无限补搜。

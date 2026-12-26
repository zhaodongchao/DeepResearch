# Deep Research 工作原理与工作流程详解

> 一份写给"想搞懂它、也想自己搭一套"的人的教程
> 覆盖：主流产品设计 → 通用运行机理 → 本机内置 `deep-research` 技能逐文件拆解 → 自建蓝图
> 整理日期：2026-12-19 ｜ 资料截至：2026-12

---

## 目录

- [0. 一页速览](#0-一页速览)
- [1. 概念边界：是什么、不是什么](#1-概念边界是什么不是什么)
- [2. 通用工作原理](#2-通用工作原理)
- [3. 主流产品是怎么设计的](#3-主流产品是怎么设计的)
- [4. 内置 deep-research 技能拆解](#4-内置-deep-research-技能拆解)
- [5. 技能 vs 产品：差距在哪](#5-技能-vs-产品差距在哪)
- [6. 自己搭一套：蓝图、伪代码与清单](#6-自己搭一套蓝图伪代码与清单)
- [7. 使用建议与常见坑](#7-使用建议与常见坑)
- [8. 参考资料](#8-参考资料)

---

## 0. 一页速览

**一句话定义**：Deep Research 是让模型在"规划 → 检索 → 阅读 → 反思 → 再检索"的循环里自主工作多轮，最后交付一份带引用来源的结构化长报告的系统。

**一个公式**：

```
Deep Research = 研究计划 + 多轮工具调用循环 + 外部记忆/上下文管理 + 综合写作 + 引用归属
```

**三个必须区分的东西**（很多人混为一谈）：

| 层次 | 是什么 | 决定什么 | 例子 |
|---|---|---|---|
| 模型层 | 被强化学习训练过的 Agent 模型，会自己搜、读、算、引用 | 单步决策质量、长程规划能力 | OpenAI o3 系列（Deep Research 版）、通义 DeepResearch-30B-A3B |
| 编排层 | 把模型、工具、子智能体、记忆串起来的控制逻辑 | 能否并行、能否恢复、成本与稳定性 | Anthropic 的 LeadResearcher + Subagent、内置 skill 的 5 个命令 |
| 交互层 | 澄清、计划确认、进度可见、可中断、导出 | 用户信任与可控感 | ChatGPT 侧边栏步骤、Gemini 可编辑计划 |

**量级感**（Anthropic 公开数据，2025-06）：

- 单智能体研究消耗约 **4×** 普通对话 token，多智能体约 **15×**；
- 多智能体（Opus 4 主 + Sonnet 4 子）比单智能体 Opus 4 在内部评测上高 **90.2%**；
- 在 BrowseComp 上，**token 用量单独解释 80% 的性能方差**；
- 并行启动 3–5 个子智能体，复杂查询耗时最多缩短 **90%**。

**和"普通搜索 + 总结"的本质差别**：不是多搜了几条，而是中间有**反思环节**——发现缺口会回去再搜，发现矛盾会交叉验证。没有循环的，都只是"搜索后总结"。

---

## 1. 概念边界：是什么、不是什么

浙江大学 2025 年 6 月的综述（arXiv:2506.12594，分析了 80+ 系统）把 Deep Research 拆成三个能力维度：

1. **智能知识发现**：自主检索、提出假设、识别模式；
2. **端到端工作流自动化**：从拆解问题到收集、分析、解释，串成完整流程；
3. **协作式智能增强**：人和 AI 共同决定方向、迭代问题。

同时给了"三不等于"：

| 不等于 | 原因 |
|---|---|
| 通用 AI 助手 | 助手回答问题；Deep Research 的核心是**自主工作流编排**，会主动规划多步任务 |
| 单一功能工具 | 文献管理、PDF 阅读只是研究的一个环节；Deep Research 追求跨环节集成 |
| 纯 LLM 套壳 | 只会写"请帮我研究 X"的 prompt 不算；必须具备**与外部环境交互**（上网、读文件、调 API）和工具编排能力 |

再补一条来自 Step-DeepResearch 技术报告的区分：

- **搜索（Search）**：针对明确查询优化检索准确性——"苹果去年股价多少"；
- **研究（Research）**：迭代过程，包含意图拆解、多源取证、交叉验证、结论推导。

---

## 2. 通用工作原理

### 2.1 核心循环

几乎所有 Deep Research 系统，剥开外壳都是同一个循环：

```mermaid
flowchart TD
    Q["用户问题<br/>（开放、多步、需要综合）"] --> P["规划 Plan<br/>拆子问题 / 生成查询 / 定报告大纲 / 估预算"]
    P --> S["检索 Search<br/>多查询变体 / 并行搜索 / 打开网页 / 读 PDF / 调 API"]
    S --> R["阅读与记录 Read & Record<br/>提炼要点 / 绑定来源 / 写入外部记忆"]
    R --> C{"反思 Reflect<br/>信息够了吗？有矛盾吗？有缺口吗？"}
    C -- "缺口 / 矛盾 / 新线索" --> P
    C -- "证据足够" --> W["综合 Synthesize<br/>按大纲写作 / 对比 / 给出结论"]
    W --> V["校验 Verify<br/>引用对齐 / 数字核对 / 标注不确定"]
    V --> O["交付报告"]
```

关键点：**反思节点是循环的入口**。产品之间的差异，主要就在"反思得多深、循环由谁驱动、上下文怎么管"。

### 2.2 一次研究的八个阶段

| # | 阶段 | 做什么 | 产物 | 典型失败模式 |
|---|---|---|---|---|
| 1 | 澄清 | 必要时反问范围、时间、地域、用途 | 研究简报 | 问题太模糊 → 全程跑偏 |
| 2 | 规划 | 拆子问题、列查询词、选来源类型、定报告骨架、分配预算 | 研究计划 / 大纲 | 计划过大烧钱，或过小漏维度 |
| 3 | 检索 | 每个子问题生成 5–10 个查询变体，并行搜索 | 候选 URL 列表 | 查询写得太长太窄，结果稀少 |
| 4 | 阅读 | 打开页面、PDF、表格，抽取要点 | 证据笔记 | 只看搜索摘要，不看原文 |
| 5 | 记录 | 每条要点绑定来源；写入外部存储 | 证据表 / 工作区 | 引用丢失，事后无法核对 |
| 6 | 反思 | 判断：够了吗？矛盾吗？过时吗？来源权威吗？ | 下一轮计划或停止信号 | 过早停止 / 无休止搜索 |
| 7 | 综合 | 按大纲写作，做对比、给判断 | 报告草稿 | 堆砌材料、没有观点 |
| 8 | 校验 | 引用对齐、数字核对、不确定标注 | 终稿 | 张冠李戴、编造链接 |

### 2.3 四维能力模型（浙大综述的"四维罗盘"）

| 维度 | 类比 | 关键技术 | 演进方向 |
|---|---|---|---|
| 基础模型与推理 | 大脑 | 长上下文、CoT/ToT、自我批判、不确定性评估 | 通用模型 → 为研究任务专门优化的模型 |
| 工具与环境交互 | 手臂 | 网页浏览（动态渲染、表单）、PDF/表格/图表解析、代码执行、专业 API/MCP | 简单搜索 API → 像人一样操作环境 |
| 任务规划与执行控制 | 中枢神经 | 分层规划、动态重规划、并行子任务、错误恢复、多智能体分工 | 线性流水线 → 动态、可自修复的工作流 |
| 知识综合与输出 | 作品 | 来源权威性评估、矛盾检测、结构化长文、可追溯引用、交互式呈现 | 文本堆砌 → 可下钻的证据链 |

### 2.4 真正的命门：上下文管理

研究做久了，上下文会膨胀到几十万 token，带来三个问题：噪音稀释注意力、超窗被截断、关键计划丢失。主流解法有四种：

| 手段 | 做法 | 代表 |
|---|---|---|
| 外部记忆 | 把计划、阶段总结写进文件/记忆区，不依赖对话历史 | Anthropic：计划写入 Memory，因为 >200k token 会被截断 |
| 子智能体隔离 | 每个子任务独立上下文窗口，只把浓缩结论回传主控 | Anthropic orchestrator-worker；通义 Research-Synthesis |
| 工作区重构 | 每轮只用上一轮最重要的输出重建精简工作区，丢掉过程噪音 | 通义 IterResearch（Heavy 模式） |
| 压缩摘要 | 接近窗口上限时总结历史、派生干净上下文的新 agent | compaction / ReSum 一类方法 |

一句话：**Deep Research 的工程质量，一半在"搜得准"，另一半在"忘得对"。**

### 2.5 两条实现路线

| 维度 | 路线 A：端到端训练 | 路线 B：通用模型 + 编排 |
|---|---|---|
| 能力来源 | 用 RL 把搜索/浏览/推理/引用"练"进模型 | 用 prompt + 工具 + 控制流"搭"出来 |
| 代表 | OpenAI Deep Research（o3 + RL）、通义 DeepResearch | Anthropic Research、Perplexity、内置 `deep-research` 技能 |
| 优点 | 单步决策强、长程稳定、无需复杂编排 | 上手快、可换模型、流程透明可改 |
| 缺点 | 训练成本高、不可控、难复现 | 依赖底座模型能力、容易在长循环中失焦 |
| 适合 | 高频、高价值的通用研究产品 | 垂直场景、企业内部、个人定制 |

现实中的产品大多是混合：底座模型（可能经过 Agentic 训练）+ 编排层 + 产品交互层。

---

## 3. 主流产品是怎么设计的

### 3.1 OpenAI Deep Research

**时间线**：2025-02-02 上线，被 OpenAI 定位为继 Operator 之后的第二个 Agent 产品，也是"用 AI 综合知识以产生新知识"的一次公开验证。初代基于 o3 的专用版本，后续随旗舰模型迭代。

**模型与训练**

- 基于 o3 推理模型，官方说明其经过**端到端强化学习**，在大量困难的浏览与推理任务上训练；
- 训练目标不是"答对题"，而是"会搜索、会打开页面、会判断信息、会引用"这一整套行为；
- 工具集：网页搜索、打开网页、读取 PDF、Python 数据分析、理解上传的图片/文件。

**产品流程**

1. 用户在 ChatGPT 里选 Deep Research 模式，输入一个开放问题；
2. 信息不足时，它会先反问澄清（预算、时间范围、关注角度）；
3. 执行中，侧边栏实时显示它的思考步骤、搜索了什么、打开了哪些页面；
4. 用户可**中断、补充方向、追加材料**，它会带着新约束继续；
5. 通常耗时 5–30 分钟，输出数页长的报告，正文内嵌可点击引用；
6. 报告可导出为 PDF / 文档。

**关键设计决策**

| 决策 | 原因 |
|---|---|
| 把过程暴露在侧边栏 | 长任务最怕黑箱；可观测性换信任 |
| 可中断、可追加指令 | 用户能在跑偏时纠偏，比事后重跑便宜 |
| 强制引用 | 让每个论断可追溯，降低幻觉伤害 |
| 反问澄清 | 前端一次澄清，省后端十次搜索 |
| 长耗时 + 配额限制 | 计算成本高，必须限流 |

**公开评测**（转引自浙大综述）：HLE 26.6%、GAIA 67.36%。在 HLE 这类博士级难题上，顶级商业系统也只有约四分之一的正确率——**这是"有深度"而不是"已可靠"**。

**局限**：单体架构、串行、慢、贵；引用真实存在但内容可能被误读；对需登录的数据库、付费墙后的内容覆盖弱。

### 3.2 Google Gemini Deep Research

**时间线**

| 时间 | 版本 | 要点 |
|---|---|---|
| 2024-12-11 | 初代（Gemini 1.5 Pro） | 第一个大规模面向消费者的 Deep Research 功能，异步执行、生成多页报告 |
| 2025 年 | Gemini 2.5 Pro 版 | 推理更强，报告可导出 Google Docs，集成 NotebookLM |
| 2025-11 | 集成 NotebookLM | 自动收集多个网页来源整理成上下文资料库 |
| 2026-04-21 | Deep Research / Deep Research Max（Gemini 3.1 Pro） | 协作规划、远程 MCP、文件与连接存储、原生图表与信息图、实时流式输出、通过 API 开放同一套基础设施 |

**产品流程**

1. 输入问题后，先产出一份**可编辑的研究计划**（要查哪些方向、报告怎么组织）；
2. 用户在执行前审查、修改、补充计划；
3. 异步后台运行：制定查询 → 阅读结果 → 识别知识缺口 → 再次搜索（官方描述的迭代式研究规划机制）；
4. 过程流式输出，可看到每一步；
5. 完成后生成结构化报告，可一键导出到 Google Docs，来源可导入 NotebookLM 变成可问答的资料库。

**关键设计决策**

| 决策 | 原因 |
|---|---|
| 计划前置确认 | 用一次人工审查换掉整轮跑偏，这是与 OpenAI"边跑边看"最大的交互差异 |
| 异步后台 + 通知 | 几十分钟的任务不适合阻塞式对话，用户可以去干别的 |
| 与 Docs / NotebookLM 打通 | 报告不是终点，来源沉淀成可复用的知识库才是 |
| 双档位：Deep Research 求快、Max 求全 | 交互式场景要响应速度，尽调类异步场景要扩展 test-time compute |
| 远程 MCP 接入专业数据源 | 从"网页搜索器"升级为"能查专业数据库的研究员" |

**设计取舍**：Gemini 路线更偏"研究助理 + 工作流组件"，强调可编排、可集成、可交付到 Workspace。

### 3.3 Anthropic Research：多智能体编排的工程范本

Anthropic 2025-06-13 公开了 Claude Research 功能的架构与踩坑记录，是理解"生产级 Deep Research 怎么搭"的最好材料。

**架构：Orchestrator-Worker**

```mermaid
flowchart TD
    U["用户查询"] --> L["LeadResearcher<br/>分析 → 制定策略 → 写计划到 Memory"]
    L --> S1["Subagent 1<br/>独立上下文"]
    L --> S2["Subagent 2<br/>独立上下文"]
    L --> S3["Subagent 3<br/>独立上下文"]
    S1 --> L2["综合结果 → 判断是否继续<br/>不够则派新子智能体 / 调策略"]
    S2 --> L2
    S3 --> L2
    L2 -- "信息足够" --> C["CitationAgent<br/>定位论断 → 标注引用"]
    C --> R["带引用的报告"]
```

- **LeadResearcher**：先想方案，把计划写进 Memory（因为上下文超 200k token 会被截断，计划不能丢在对话里）；
- **Subagent**：各自在独立上下文里搜索，用交错思考（interleaved thinking）评估每次工具返回，再把最重要的发现回传；
- **CitationAgent**：独立角色，专门负责把论断和来源对上号；
- 同步执行：等一批子智能体全部返回再进下一步，协调简单但一个慢子智能体就阻塞全队（已知局限，正在向异步演进）。

**为什么用多智能体**

- 研究是开放式问题，无法预先硬编码路径；
- 搜索的本质是压缩：子智能体是"智能过滤器"，各自探索一个侧面，只把浓缩 token 交回主控；
- 关注点分离降低路径依赖：不同工具、不同 prompt、不同轨迹；
- 只适合**广度优先**任务；编码类任务可并行部分少，多智能体收益小。

**关键数字**

| 指标 | 数值 |
|---|---|
| 多智能体 vs 单智能体（内部评测） | +90.2% |
| token 消耗（单 / 多） | 4× / 15× 普通对话 |
| token 用量对性能方差的解释力 | 80%（另两个因素：工具调用次数、模型选择） |
| 并行 3–5 个子智能体 | 复杂查询耗时最多 −90% |
| 重写工具描述后任务耗时 | −40% |
| 起步评估所需样本 | 约 20 条真实查询即可看出 prompt 改动效果 |

**八条 prompt 经验**

1. 像你的 agent 一样思考：用与线上完全相同的 prompt 和工具做模拟环境，逐步观察失败模式；
2. 教会主控如何委派：每个子任务必须写清**目标、输出格式、工具与来源指引、任务边界**（早期只写"研究半导体短缺"，结果三个子智能体重复调查同一年的供应链）；
3. 按复杂度缩放投入：简单事实 1 个 agent 3–10 次调用；直接对比 2–4 个子智能体各 10–15 次；复杂研究 >10 个子智能体分工；
4. 工具描述就是接口：描述不清，agent 会走完全错误的路；
5. 让 agent 自我改进：用专门的 tool-testing agent 反复试错、重写工具描述；
6. 先广后窄：先短而宽的查询探全景，再逐步收窄（模型默认倾向写又长又具体的查询）；
7. 引导思考过程：extended thinking 当草稿纸做规划，子智能体在每次工具返回后做交错思考；
8. 并行工具调用：主控并行派 3–5 个子智能体，子智能体并行调 3 个以上工具。

**评估方法**

- 多智能体同一输入可能走不同合法路径，不能查"是否按预设步骤走"，只能查"结果对不对 + 过程合理不合理"；
- LLM-as-judge 的 rubric：事实准确性、引用准确性、完整性、来源质量、工具效率；单次调用输出 0–1 分 + pass/fail 最稳定；
- 人工评估补盲：发现过"偏好 SEO 内容农场而非权威来源"的隐蔽偏差，靠来源质量启发式修正；
- 约 20 条用例就能开始迭代，别等大评测集。

**生产可靠性（最容易被忽略的部分）**

- Agent 有状态，小故障会复合放大 → 断点续传 + 重试 + 检查点 + 把工具故障告诉 agent 让它自己换路；
- 全链路 tracing，监控决策模式而非对话内容；
- 彩虹部署（新旧版本并行、流量渐进切换），避免打断进行中的 agent；
- 长任务对话管理：阶段总结写外部记忆，接近上限就派生干净上下文的新 agent 接手；
- 子智能体输出落盘成 artifact，只把轻量引用交回协调者，避免"传话游戏"丢信息。

**踩过的坑**

| 坑 | 解决 |
|---|---|
| 简单查询也派生 50 个子智能体 | 把缩放规则写进 prompt |
| 无休止搜索不存在的来源 | "已有足够结果即停"的启发式 |
| 子智能体重复劳动、漏查 | 详细委派说明 |
| 上下文截断丢计划 | 计划写 Memory |
| 偏好内容农场 | 来源质量启发式 |
| 更新部署打断运行中任务 | 彩虹部署 |

### 3.4 Perplexity 与其他

- **Perplexity Deep Research**：界面友好、有免费额度，HLE 21.1%（综述数据）；架构被综述归为混合式（单体规划 + 多智能体探索 + 管道式后处理）；
- **Manus**：以工具集成与工作流见长，GAIA 86.5%（综述数据）——说明"工具和流程"和"智商"同样重要；
- **Skywork DeepResearchAgent**（2025-05 上线，v2 2025-08）：开源分层多智能体，顶层规划 agent 协调多个下层专业 agent，v2 增加多模态调研与浏览器智能体，在 GAIA、BrowseComp 上取得 SOTA；
- **smolagents/open_deep_research**、**dzhng/deep-research**：开源实现，前者偏多智能体，后者偏模块化管道；
- **Search-R1**：用 RL 训练模型"边推理边搜索"的开源框架，是复现 OpenAI 路线的重要参考。

### 3.5 通义 DeepResearch：端到端训练的开源范本

2025-09-17 阿里通义开源，首个性能对标 OpenAI Deep Research 的全开源 Web Agent（模型 + 框架 + 训练方案）。技术报告：arXiv:2510.24701。

**模型**：Tongyi-DeepResearch-30B-A3B（MoE，总参 30B，每 token 激活 3B），上下文 128K。

**两种推理模式**

| 模式 | 机制 | 特点 |
|---|---|---|
| ReAct | 严格的"思考 → 行动 → 观察"循环，多轮迭代 | 简单通用，受 Bitter Lesson 启发，不加提示工程也能发挥固有能力 |
| Heavy（深度模式） | **IterResearch**：把长任务拆成若干研究回合，每轮只用上一轮最重要的输出重建精简工作区，分析问题、把关键发现并入一份不断演化的核心报告，再决定继续查还是作答 | 解决单上下文无限膨胀导致的认知瓶颈与噪音污染 |
| Research-Synthesis | 并行跑多个 IterResearch Agent 探索同一问题，最后整合各自报告 | 在有限上下文窗口内覆盖更多研究路径 |

**训练链路：Agentic CPT → SFT → RL**

1. **Agentic 增量预训练（CPT）**：用 AgentFounder 合成数据——以实体为锚构建开放世界知识记忆，生成多风格问答，合成单步规划/推理动作与多步决策动作，让基座先"会用工具"；
2. **SFT 冷启动**：基于 ReAct 与 IterResearch 两种范式做拒绝采样，构造融合推理、规划、工具使用的轨迹；
3. **On-policy RL**：基于 GRPO 改造——token 级策略梯度损失、留一法降方差、剔除未生成最终答案的负样本以防格式崩溃、大 batch + 大 group 代替动态采样；
4. **基础设施**：离线维基 + 自定义工具搭模拟训练环境；工具沙盒做缓存/重试/并发；数据漏斗随训练动态调数据；rLLM 上实现异步 RL。

**数据合成**：WebWalker（点击流逆向）→ WebSailor / WebSailor-V2（知识图谱随机游走 + 可控混淆难度）→ WebShaper（集合论形式化建模信息搜索问题）→ 博士级学术问答的迭代升级循环。

**评测**：HLE 32.9、BrowseComp-EN 43.4、BrowseComp-ZH 46.7、xbench-DeepSearch 75.0，超过当时所有开源与闭源 Deep Research Agent。

**一个反直觉结论**：直接在 BrowseComp 测试集上训练，效果远不如用自己合成的数据——**数据质量与训练环境稳定性，比算法技巧更决定 RL 成败**。

### 3.6 四种架构模式（浙大综述）

| 架构 | 工作方式 | 优点 | 缺点 | 代表 |
|---|---|---|---|---|
| 单体式 | 一个中央大脑 + 统一记忆，所有工具围绕它转 | 逻辑连贯、易实现 | 难并行、难扩展 | OpenAI Deep Research 早期版本、单 agent 开源项目 |
| 管道式 | 固定流水线：搜索 → 清洗 → 摘要 → 写作 | 模块化、可替换 | 线性僵硬，发现缺口难回流 | n8n 类工作流、dzhng/deep-research |
| 多智能体 | 规划/搜索/分析/批判/写作各角色协作 | 擅长并行、可扩展 | 协调复杂、成本高 | smolagents/open_deep_research、TARS、Skywork |
| 混合式 | 顶层规划 + 管道子流程 + 多智能体探索 | 最灵活 | 实现难度最高 | Perplexity、Camel-AI/OWL 等成熟商业系统 |

### 3.7 产品设计要点清单（七层）

设计一个 Deep Research 产品，逐层回答这些问题：

**① 交互层**
- 什么时候反问澄清？问几个问题？（OpenAI：必要才问；Gemini：先出计划给你改）
- 计划要不要前置确认？还是边跑边看？
- 进度展示到什么粒度？（搜索词、打开的页面、当前子问题）
- 能否中断、追加指令、中途加文件？
- 报告怎么交付？（站内、PDF、Docs、NotebookLM、API 回调）

**② 编排层**
- 谁做规划？主控 agent 还是独立 planner？
- 循环停止条件是什么？（证据覆盖度、预算耗尽、无新信息）
- 并行度多少？同步还是异步？一个子任务卡住怎么办？
- 重试、降级、断点续传怎么做？

**③ 模型层**
- 规划用大模型、执行用小模型的分级策略？
- 上下文窗口多大？超窗策略（截断/压缩/重构/派生新 agent）？
- 是否需要 Agentic 训练（CPT/SFT/RL）？

**④ 工具层**
- 搜索 API、网页抓取、PDF 解析、代码执行、MCP/专业数据源；
- 每个工具的描述是否清晰、唯一、经过测试？
- 工具返回是否结构化、可截断、带元数据（日期、作者、权威性）？

**⑤ 上下文层**
- 外部记忆存什么？（计划、证据表、阶段总结）
- 子智能体结果落盘还是回传全文？
- 如何防止"传话游戏"丢信息？

**⑥ 质量层**
- 引用如何绑定到具体论断？
- 是否做矛盾检测、时效检查、来源分级？
- 不确定的结论是否显式标注？
- 是否有 LLM judge / 人工抽检的评估闭环？

**⑦ 成本层**
- 按复杂度动态分配预算（Anthropic 的缩放规则）；
- token 消耗监控（15× 是常态，不是异常）；
- 配额、排队、缓存、结果复用。

### 3.8 常用评测基准

| 基准 | 测什么 | 备注 |
|---|---|---|
| HLE（Humanity's Last Exam） | 前沿科学与复杂推理 | 极难，OpenAI 26.6%、Perplexity 21.1%、通义 32.9% |
| BrowseComp | 浏览型 agent 找难以找到的信息 | 看 token 用量、工具调用次数与模型选择 |
| GAIA | 通用助手任务 | Manus 86.5%、OpenAI 67.36% |
| xbench-DeepSearch | 中文深度搜索 | 通义 75.0 |
| FRAMES / WebWalkerQA | 多跳检索与网页遍历 | 常用于中文/多跳场景 |

---

## 4. 内置 deep-research 技能拆解

> 位置：`~/.workbuddy-ai/skills/deep-research/`（本机）
> 来源：GitHub `Weizhena/Deep-Research-skills`，MIT，v1.0.0
> 灵感：RhinoInsight — Improving Deep Research through Control Mechanisms for Model Behavior and Context
> 一句话定位：**不是模型，而是一套把"研究"变成可检查、可中断、可续跑、可验证流水线的控制框架**。它靠 prompt + 文件系统 + 子代理 + 校验脚本工作，模型能力来自宿主。

### 4.1 文件地图

```
deep-research/
├── SKILL.md                      # 总入口：5 个命令、工作流图、目录说明
├── _skillhub_meta.json           # 市场元数据（来源、版本、示例）
├── research/SKILL.md             # /research  生成 outline.yaml + fields.yaml
├── research/validate_json.py     # 字段覆盖校验脚本（被 deep 阶段调用）
├── research-deep/SKILL.md        # /research-deep  分批并行搜索
├── research-report/SKILL.md      # /research-report  汇总成 report.md
├── research-add-items/SKILL.md   # /research-add-items  追加调研对象
├── research-add-fields/SKILL.md  # /research-add-fields 追加字段
├── research-en/                  # 英文镜像（5 个命令各一份）
├── agents/
│   ├── web-search-agent.md       # 搜索子代理人格与 SOP（Claude 版）
│   ├── web-search-opencode.md    # opencode 适配版（gpt-5.4，工具白名单）
│   └── web-search-modules/       # 5 个场景策略模块
│       ├── github-debug.md       #   GitHub Issue / 报错调试
│       ├── general-web.md        #   新闻、产品对比、最佳实践
│       ├── academic-papers.md    #   论文、学术
│       ├── chinese-tech.md       #   CSDN/掘金/知乎等技术社区
│       └── stackoverflow.md      #   技术问答
└── _icon.png
```

### 4.2 数据契约（整个技能围绕这 4 个文件转）

**`{topic_slug}/outline.yaml`** —— 调研什么、怎么跑

```yaml
topic: AI Agent 工作流产品
items:
  - name: Dify
    category: 开源平台
    description: 开源 LLM 应用开发平台，工作流编排见长
  - name: Coze
    category: 国内平台
    description: 字节跳动的一站式 Bot/工作流平台
execution:
  batch_size: 2          # 并行 agent 数量
  items_per_agent: 3     # 每个 agent 负责几个 item
  output_dir: ./results
```

**`{topic_slug}/fields.yaml`** —— 每个 item 要采哪些字段

```yaml
field_categories:
  - category: 基本信息
    fields:
      - name: name
        description: 产品名称
        detail_level: 极简
        required: true
      - name: release_date
        description: 首次发布时间
        detail_level: 简要
        required: false
  - category: 商业信息
    fields:
      - name: pricing
        description: 定价模式与主要档位价格
        detail_level: 详细
        required: false
uncertain: []            # 预留：不确定字段（deep 阶段自动填充）
```

**`results/{item_slug}.json`** —— 单个 item 的调研结果（扁平或按 category 嵌套均可）

```json
{
  "name": "Dify",
  "release_date": "2023-05",
  "pricing": "开源版免费；云版按团队规模订阅……",
  "github_stars": 100000,
  "uncertain": ["enterprise_customers"]
}
```

**`report.md`** —— 最终汇总报告（目录带锚点 + 摘要字段，正文按字段分类展开，跳过不确定值）

### 4.3 命令一：`/research <topic>` —— 先出"问卷"，再去找答案

执行流程（`research/SKILL.md`）：

| Step | 动作 | 设计意图 |
|---|---|---|
| 1 | **模型先验**：不搜索，直接用模型已有知识生成 items 列表和字段框架，用 AskUserQuestion 让用户确认增减 | 先给骨架再检索，比"从零搜"快且全；第一道人工检查点 |
| 2 | **Web 补充**：问时间范围（最近 6 个月 / 2024 至今 / 不限），启动 1 个 web-search-agent，带着已有框架去搜"遗漏的 items 和新字段" | 模型先验有截止日期，检索负责补时效与新对象 |
| 3 | **询问已有字段**：用户是否已有 fields 文件，有则读取合并 | 尊重用户既有 schema，便于复用 |
| 4 | **生成两个文件**：`outline.yaml`（items + execution，batch_size 和 items_per_agent 需用户确认）+ `fields.yaml`（分类、name、description、detail_level、required、uncertain） | 把"要查什么"固化成契约，后续阶段只认文件 |
| 5 | **展示确认**：建目录 `./{topic_slug}/`，保存并展示 | 第二道人工检查点 |

**两个值得学的细节**

1. **"硬约束"复述**：Step 2 的 prompt 模板要求"必须严格复述，仅替换变量，禁止改写结构或措辞"。因为长 prompt 经模型转述容易漂移，导致子代理输出格式不可解析。这是用规则对抗模型自由发挥的典型手法。
2. **`detail_level` 三档（极简 → 简要 → 详细）**：同一个字段可以按需要控制调研深度，避免"每个字段都写 500 字"浪费 token。

**Step 2 的子代理 prompt 模板（原文）**

```text
## 任务
调研话题: {topic}
当前日期: {YYYY-MM-DD}

基于以下初步框架，补充最新items和推荐调研字段。

## 已有框架
{step1_output}

## 目标
1. 验证已有items是否遗漏重要对象
2. 根据遗漏对象进行补充items
3. 继续搜索{topic}相关且{time_range}内的items并补充
4. 补充新fields

## 输出要求
直接返回结构化结果（不写文件）：

### 补充Items
- item_name: 简要说明（为什么应该加入）
...
### 推荐补充字段
- field_name: 字段描述（为什么需要这个维度）
...
### 信息来源
- [来源1](url1)
```

### 4.4 命令二：`/research-deep` —— 并行、分批、可续跑

执行流程（`research-deep/SKILL.md`）：

| Step | 动作 | 机制解读 |
|---|---|---|
| 1 | 自动定位 `*/outline.yaml`，读取 items 与 execution 配置 | 无参数设计，靠约定目录结构 |
| 2 | **断点续传**：检查 output_dir 下已完成的 JSON，跳过已完成 items | 长任务失败后不用重跑，省钱省时 |
| 3 | **分批执行**：按 batch_size 分批，**每批完成后需用户同意才进下一批**；每个 agent 负责 items_per_agent 个 item；后台并行；**禁用 task output** | 批处理控制并发与成本；人工闸门防止一次性烧完；禁用 task output 是因为结果已落盘，回传长文只会污染主上下文 |
| 4 | 等待、启动下一批、显示进度 | 同步批次模型，简单可控 |
| 5 | 汇总：完成数、失败/不确定 items、输出目录 | 交付可核对的清单 |

**子代理 prompt 模板（原文）**

```text
## 任务
调研 {item_related_info}，输出结构化JSON到 {output_path}

## 字段定义
读取 {fields_path} 获取所有字段定义

## 输出要求
1. 按fields.yaml定义的字段输出JSON
2. 不确定的字段值标注[不确定]
3. JSON末尾添加uncertain数组，列出所有不确定的字段名
4. 所有字段值必须使用中文输出（调研过程可用英文，但最终JSON值为中文）

## 输出路径
{output_path}

## 验证
完成JSON输出后，运行验证脚本确保字段完整覆盖：
python ~/.claude/skills/research/validate_json.py -f {fields_path} -j {output_path}
验证通过后才算完成任务。
```

**四层约束，层层收口**

1. **schema 约束**：只认 fields.yaml 定义的字段；
2. **诚实约束**：不确定就写 `[不确定]` 并登记进 `uncertain` 数组，不允许编；
3. **语言约束**：最终值必须中文；
4. **机器验证**：跑 `validate_json.py`，必填字段没覆盖就算任务没完成。

**`validate_json.py` 工作逻辑**（约 160 行，纯标准库 + PyYAML）

```
load_fields_yaml(fields.yaml)
  ├─ all_fields        所有定义的字段名
  ├─ required_fields   其中 required: true 的
  └─ field_categories  字段 → 分类 映射

extract_json_fields(item.json)
  ├─ 用栈遍历 dict/list
  ├─ 跳过 _source_file、uncertain 两个内部键
  └─ 识别 CATEGORY_MAPPING 里的嵌套分类键（如 basic_info），进入其子 dict 继续取字段

validate_json()
  ├─ covered = 定义字段 ∩ JSON字段
  ├─ missing = 定义字段 − JSON字段
  ├─ extra   = JSON字段 − 定义字段（允许，记为"额外字段"）
  ├─ missing_required / missing_optional 分开统计
  └─ valid = 必填字段零缺失
```

- 通过 → 打印覆盖率与警告；不通过 → 进程以退出码 1 结束，子代理必须补查；
- 还支持 `--dir` 批量校验整个 results 目录、`--quiet` 只看摘要。

> 这个脚本是整套技能里唯一的"确定性判定"：它把"调研完整不完整"从主观感觉变成了可执行、可复现的检查。**这是它最值得抄的设计。**

### 4.5 命令三：`/research-report` —— 让脚本写报告，而不是让模型写

执行流程：

| Step | 动作 | 为什么这样做 |
|---|---|---|
| 1 | 定位 `*/outline.yaml`，读 topic 和 output_dir | 同上，约定优于配置 |
| 2 | 扫描所有 JSON，提取数值型/简短指标（stars、cites、score、估值、发布日期……），用 AskUserQuestion 给**动态选项**问用户：目录里想显示哪些字段 | 报告目录要一眼可比，但哪些指标重要因主题而异，让用户选 |
| 3 | **生成 `generate_report.py`** 而不是直接写 markdown | 报告可能有几十个 item、几百个字段，模型手写必漏；脚本可重跑、可审计、可改 |
| 4 | 执行脚本 → 产出 `report.md` | 确定性地汇总 |

**脚本必须处理的 5 个技术要点**（skill 里写得很细）

1. **JSON 结构兼容**：扁平 `{"name": ...}` 与嵌套 `{"basic_info": {"name": ...}}` 都要支持；查找顺序：顶层 → category 映射 key → 遍历所有嵌套 dict；
2. **Category 多语言映射**：fields.yaml 的中文分类与 JSON 的英文 key 可能任意组合，必须建双向映射表 `CATEGORY_MAPPING`（基本信息 ↔ basic_info 等）；
3. **复杂值格式化**：dict 列表（如融资历史、关键事件）每项一行用 ` | ` 分隔 kv；短列表逗号连接、长列表换行；嵌套 dict 递归；超过 100 字符的长文本加 `<br>` 或 blockquote；
4. **额外字段收集**：JSON 里有但 fields 没定义的字段归入"其他信息"，但要过滤 `_source_file`、`uncertain` 和分类顶级 key；`uncertain` 数组逐行显示；
5. **不确定值跳过**：值含 `[不确定]`、字段名在 `uncertain` 数组里、值为 None/空字符串——三种情况一律不写进报告。

**目录格式要求**：每个 item 一行，含序号、锚点链接、用户选的摘要字段：

```markdown
1. [Dify](#dify) - Stars: 100k | 定价: 开源免费
2. [Coze](#coze) - 定价: 免费+付费
```

**设计哲学**：写作阶段模型只负责"决定结构"（生成脚本），不负责"搬运内容"（执行脚本）。这样既避免长文生成遗漏，也保证同一批数据重跑结果一致。

### 4.6 搜索子代理：`web-search-agent`

`agents/web-search-agent.md` 是一个独立子代理的完整人设 + SOP（Claude 版指定 `model: opus`；opencode 版指定 `openai/gpt-5.4`、`temperature: 0.4`、工具白名单 read/bash/web_search/web_fetch，禁写文件）。

**方法论五步**

0. **先取日期**：`date +%Y-%m-%d`，时间敏感搜索必须知道今天是几号；
1. **查询生成**：一个主题生成 **5–10 个查询变体**——技术术语、报错原文（加引号精确匹配）、库名、常见拼写错误、新手/专家不同说法、问题与解法双向搜、版本号与环境；
   - **强制模块加载**：调 WebSearch 前必须先 Read 对应的策略模块，跳过即违规；
2. **来源优先级**：按模块里的来源清单逐个系统性地搜，多模块时合并去重；
3. **信息收集标准**：不只读前几条；注意日期与版本；找模式；记录不同方案与权衡；识别权威来源；检查是否已被新版本解决；
4. **编译标准**：调用方格式优先 → 先给 2–3 句核心发现 → 按相关性与可靠性组织 → 所有来源给直链 → 冲突信息要说明差异 → 实验性方案明确标注；
5. **质量自检**：多源验证、区分推测与事实、区分官方方案与社区 workaround、标注过时信息、信息不足时如实说明搜了什么、缺什么。

**模块路由**

| 场景 | 加载模块 | 主攻来源 |
|---|---|---|
| 报错 / bug / 版本问题 | github-debug | GitHub Issues（open + closed），精确报错加引号 |
| 新闻 / 产品对比 / 最佳实践 | general-web | 官方文档、Reddit、HN、Dev.to、Medium、X |
| 论文 / 算法原理 | academic-papers | Google Scholar、arXiv、HF Papers、bioRxiv、Semantic Scholar、ACM/IEEE |
| 中文技术问题 | chinese-tech | CSDN、掘金、SegmentFault、知乎、博客园、V2EX、云社区 |
| 编程问答 | stackoverflow | Stack Overflow / Stack Exchange |

单域任务只加载一个模块；跨域任务加载多个并合并来源。模块化的好处：策略可按场景替换，不用把几十条来源塞进一个 prompt。

**输出格式**：调用方指定格式优先，但 `## Sources and References` **永远必填**。

### 4.7 辅助命令

| 命令 | 作用 | 关键点 |
|---|---|---|
| `/research-add-items` | 向 outline.yaml 追加调研对象 | 并行做两件事：问用户要补什么 + 问是否启动 agent 搜更多；去重后原地更新 |
| `/research-add-fields` | 向 fields.yaml 追加字段 | 用户直接给 or agent 搜领域常用字段；确认后原地更新，可指定分类与 detail_level |

两个命令都体现"原地增量修改 + 用户确认"，支持调研过程中发现遗漏随时补。

### 4.8 设计思想提炼（7 条，可直接迁移）

1. **文件系统即状态机**：大纲、字段、结果、报告全是文件 → 可恢复、可审计、可并行、可版本管理；
2. **人在环上，只在关键决策点**：大纲确认、时间范围、batch_size、摘要字段——不打断执行细节，只卡会烧钱或定方向的地方；
3. **契约先行**：fields.yaml 是数据 schema，先定"采什么"，再谈"采得怎样"；
4. **不确定性显式化**：`[不确定]` + `uncertain` 数组，宁可留空也不编造；
5. **验证闭环**：validate_json.py 让"完整"变成可执行检查，不通过就返工；
6. **关注点分离 + 上下文隔离**：子代理独立上下文、结果落盘、主流程只读文件，避免长文污染与传话丢失；
7. **确定性交还脚本**：报告汇总用 Python，不用模型自由发挥。

### 4.9 一次完整推演的产物形态（示意）

```text
AI-Agent工作流产品/
├── outline.yaml
├── fields.yaml
├── results/
│   ├── Dify.json
│   ├── Coze.json
│   └── n8n.json
├── generate_report.py
└── report.md
```

```markdown
# AI Agent 工作流产品调研报告

## 目录
1. [Dify](#dify) - Stars: 100k | 定价: 开源免费
2. [Coze](#coze) - 定价: 免费 + 付费
3. [n8n](#n8n) - Stars: 120k | 定价: 开源 + 云订阅

## Dify
### 基本信息
- **name**: Dify
- **release_date**: 2023-05
### 商业信息
- **pricing**: 开源版免费；云版按团队规模订阅……
```

---

## 5. 技能 vs 产品：差距在哪

| 维度 | 内置 `deep-research` 技能 | 产品级 Deep Research |
|---|---|---|
| 循环方式 | **广度优先、单轮**：每个 item 一个子代理搜一轮写 JSON | **多轮迭代**：反思 → 补搜 → 再反思 |
| 规划 | 模型先验 + 一次 web 补充，人工确认 | 自动动态重规划（Gemini 可编辑计划） |
| 模型 | 宿主通用模型，无专门训练 | o3 / Gemini / 通义等经过 Agentic 训练 |
| 并行 | 按 batch 并行子代理 | 并行子代理 + 并行工具调用 + 异步 |
| 上下文管理 | 结果落盘、子代理隔离 | 记忆、工作区重构、压缩、artifact 系统 |
| 引用 | 靠字段约定与子代理自觉 | 论断级引用绑定、CitationAgent、可点击 |
| 质量校验 | validate_json 字段覆盖 + 不确定标注 | LLM judge、矛盾检测、来源分级、人工评估 |
| 交互 | 命令 + 问答确认 | 进度流式、可中断、可追加、导出、集成 |
| 成本控制 | batch_size、items_per_agent、人工闸门 | 按复杂度缩放预算、配额、缓存 |
| 适合 | 多对象横向对比、字段化调研、可控可复现 | 开放式深度报告、尽调、文献综述 |

**结论**：这个技能不是"迷你版 OpenAI Deep Research"，而是另一种范式——**把研究变成"填表"**：先定对象和字段，再并行取证，最后确定性汇总。它牺牲了迭代深度，换来了可控性、可恢复性和横向可比性。

**已知实现细节 / 移植坑**

- 子代理 prompt 里的路径硬编码为 `~/.claude/skills/research/validate_json.py` 和 `~/.claude/agents/web-search-modules/`，在本机实际位于 `~/.workbuddy-ai/skills/deep-research/` 下，跨宿主使用需改路径；
- `research-en/` 是整套中文命令的英文镜像，改中文版时记得同步；
- `research-deep` 的 prompt 模板要求读 fields.yaml 绝对路径，主流程需正确传入；
- 报告生成脚本依赖 PyYAML，环境需预装。

---

## 6. 自己搭一套：蓝图、伪代码与清单

### 6.1 最小可用版：单 agent ReAct 循环

```python
def deep_research(question, max_rounds=8, token_budget=200_000):
    plan = llm.plan(question)                    # 拆子问题 + 报告大纲
    notes, sources = [], []                      # 外部记忆

    for round in range(max_rounds):
        gaps = llm.find_gaps(plan, notes)        # 反思：还缺什么
        if not gaps:
            break
        for gap in gaps:
            for query in llm.expand_queries(gap, n=5):
                for url in search(query):
                    page = fetch_and_extract(url)          # 网页/PDF → 文本
                    note = llm.extract(page, gap, schema)  # 按字段抽取 + 来源
                    notes.append(note); sources.append(url)

    draft = llm.write_report(plan, notes)        # 按大纲写作
    cited = llm.attach_citations(draft, sources) # 论断 ↔ 来源
    return verify_citations(cited)               # 校验引用、标注不确定
```

### 6.2 多智能体版

```mermaid
flowchart TD
    A["Planner<br/>研究计划 + 子问题 + 预算"] --> B["Lead / Orchestrator"]
    B --> C1["Searcher 1"]
    B --> C2["Searcher 2"]
    B --> C3["Searcher 3"]
    C1 --> D["证据池<br/>notes.json / sources.json"]
    C2 --> D
    C3 --> D
    D --> E["Critic<br/>缺口 / 矛盾 / 来源质量"]
    E -- "不通过" --> B
    E -- "通过" --> F["Writer<br/>按大纲成稿"]
    F --> G["Citation Checker<br/>引用对齐"]
    G --> H["report.md"]
```

### 6.3 四个关键 prompt 骨架

**Planner**

```text
你是研究规划师。针对问题「{question}」，输出：
1) 5–8 个子问题，标注优先级与依赖关系；
2) 每个子问题的查询词（先宽后窄，3–5 个）；
3) 报告大纲（章节 + 每章要回答的问题）；
4) 预算：预计搜索次数、打开页面数。
只输出 JSON。
```

**Searcher**

```text
你是检索专员。任务：{sub_question}。
输出格式：{schema}
要求：先读策略模块；每个子问题生成 5–10 个查询变体；每条发现必须附 URL 与日期；
不确定的写 [不确定] 并列入 uncertain 数组；不要编造。
```

**Critic**

```text
对照研究计划检查证据池：
- 哪些子问题没有证据？哪些只有单一来源？
- 哪些数据相互矛盾？哪些来源权威性不足或已过时？
输出：缺口列表（含建议查询词）、矛盾列表、是否可进入写作。
```

**Writer**

```text
按大纲写作。要求：
- 每个事实性论断后用 [n] 标注来源；
- 对矛盾数据并列呈现并说明取舍；
- 不确定的结论用"尚不确定"标注，不得虚构；
- 结尾给出"局限与未解决问题"一节。
```

### 6.4 上线前检查清单

- [ ] 计划会写进外部记忆，超窗不丢
- [ ] 每个子任务有明确目标、输出格式、来源指引、边界
- [ ] 查询先宽后窄，单子问题 5–10 个变体
- [ ] 预算按复杂度缩放，有停止条件
- [ ] 子代理上下文隔离，结果落盘
- [ ] 引用绑定到论断，不只在文末堆链接
- [ ] 矛盾与不确定显式标注
- [ ] 字段/结果有机器可验证的校验
- [ ] 支持断点续传与失败重试
- [ ] 全链路 tracing，能定位"是查询差、来源差还是工具挂"
- [ ] 约 20 条真实用例的评估集 + LLM judge rubric
- [ ] 成本监控（4×/15× token 预期）

---

## 7. 使用建议与常见坑

**提问侧**

- 给范围、时间、地域、用途、输出格式；一句话主题也能跑，但报告会泛；
- 想要横向对比，用"对象 × 字段"的调研（内置技能正是为此设计）；想要开放式洞察，用产品级 Deep Research；
- 善用人工闸门：大纲、batch_size、摘要字段这几步的确认，直接决定最终质量。

**核验侧**

- 引用真实 ≠ 内容正确：关键数字、日期、引语要点开原文核对；
- 注意来源偏向：模型和搜索排序都偏好可读性高的内容，权威但排名低的来源容易被忽略；
- 区分"官方方案"与"社区 workaround"，区分"已解决"与"已过时"。

**工程侧**

- 别对简单查询用 Deep Research，成本和延迟都不划算；
- 多智能体的收益来自"广度并行"，有强依赖的任务不适合；
- 长任务必须做断点续传和状态检查点，否则一次故障全盘重来；
- 模型升级往往比加 token 预算更有效（Anthropic：Sonnet 4 的收益 > Sonnet 3.7 双倍 token）；
- 数据与环境的稳定性比算法技巧更决定 Agentic RL 的成败（通义）。

---

## 8. 参考资料

**产品与工程**

- OpenAI, *Introducing deep research*（2025-02-02）
- Google, *Gemini Deep Research*（2024-12-11）；Google, *Deep Research & Deep Research Max on Gemini 3.1 Pro*（2026-04-21，含远程 MCP、原生图表、协作规划）
- Anthropic, *How we built our multi-agent research system*（2025-06-13）
- Perplexity Deep Research 官方说明

**论文与技术报告**

- *A Comprehensive Survey of Deep Research: Systems, Methodologies, and Applications*，浙江大学，arXiv:2506.12594
- *Tongyi DeepResearch Technical Report*，arXiv:2510.24701；代码：github.com/Alibaba-NLP/DeepResearch
- *Step-DeepResearch Technical Report*（阶跃星辰）
- *Search-R1*：用 RL 训练搜索推理的开源框架
- *RhinoInsight*：通过控制模型行为与上下文改进 Deep Research

**开源项目**

- Weizhena/Deep-Research-skills（本机内置技能来源，MIT）
- SkyworkAI/DeepResearchAgent
- huggingface/smolagents — open_deep_research
- dzhng/deep-research

**评测基准**

- Humanity's Last Exam（HLE）、BrowseComp、GAIA、xbench-DeepSearch、FRAMES、WebWalkerQA

---

*本文档中标注"推测/未公开"处为官方未披露的实现细节；产品版本与评测数据截至 2026 年 12 月，迭代较快，请以官方最新说明为准。*

---

> **配套可执行模板**：`deep-research-template/`（与本文件同目录）。含 `run_research.py` 多轮研究执行器（`--demo` 可离线跑通）、`init_topic.py` / `validate_json.py` / `generate_report.py` 对象×字段调研流水线、5 个角色提示词与 2 个可运行示例，用法见该目录 `README.md`。

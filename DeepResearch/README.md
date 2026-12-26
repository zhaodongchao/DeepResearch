# DeepResearch

Deep Research（深度研究）的学习笔记与可执行模板：从主流产品架构到内置 `deep-research` 技能拆解，再到能直接跑的最小实现。

## 目录

| 路径 | 内容 |
|---|---|
| [`DeepResearch工作原理与工作流详解.md`](./DeepResearch工作原理与工作流详解.md) | 教程正文：通用原理 → OpenAI / Gemini / Anthropic / 通义产品设计 → 内置技能逐文件拆解 → 自建蓝图与检查清单 |
| [`deep-research-template/`](./deep-research-template/README.md) | 可执行模板包：多轮研究执行器、对象×字段调研流水线、5 个角色提示词、2 个可运行示例 |
| [`multi-agent-research/`](./multi-agent-research/README.md) | 多智能体版 Deep Research skill：Lead + 并行 Researcher + Critic + 红队 Critic + Fact Checker + Analyst + Judge + Writer + 引用校验；含方案对比、安装说明与四轮真实运行样例（2026 年中国新型储能竞争格局，v4 含 4 张对比表与 3 张图表） |
| [`tools/gh_push.py`](./tools/gh_push.py) | 备用推送工具：当 `github.com` 的 git 通道被网络拦截时，通过 GitHub API（Git Data）把本地 HEAD 推到 origin，并校验远端 blob 与本地一致 |

## 快速开始

```bash
cd deep-research-template

# 场景 A：离线跑通多轮研究流程（不需要任何 key）
python scripts/run_research.py --question "AI Agent 工作流产品的现状与竞争格局" \
  --out examples/demo-open-research --demo

# 场景 B：字段校验 + 生成对比报告
python scripts/validate_json.py -f examples/ai-agent-products/fields.yaml -d examples/ai-agent-products/results
python scripts/generate_report.py --topic-dir examples/ai-agent-products
```

环境：Python 3.9+，`validate_json.py` / `generate_report.py` 需要 `pip install pyyaml`，其余脚本仅用标准库。

## 说明

- 示例项目（Dify / Coze / n8n）中的数据为演示用示例数据，未核实，请勿当作事实引用；
- `--demo` 模式产出为合成内容，仅用于验证流程；
- 真实运行需要 `OPENAI_API_KEY`（任何 OpenAI 兼容接口）与 `TAVILY_API_KEY`，详见模板包 README。

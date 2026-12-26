# 学习研究（个人自用仓库）

个人学习研究工作区，包含两个目录：

| 路径 | 说明 |
|---|---|
| [`DeepResearch/`](./DeepResearch/README.md) | 主内容：Deep Research 教程文档、可执行模板包、多智能体 skill（7 个角色 + 3 个脚本）与四轮实跑样例、推送工具 |
| [`.workbuddy-ai/`](./.workbuddy-ai/) | WorkBuddy / CodeBuddy 项目级配置：`memory/` 工作日志、`scripts/gh_push.py` 推送脚本、`skills/multi-agent-research/` 已安装技能副本 |

## 说明

- `.workbuddy-ai/skills/multi-agent-research/` 是 `DeepResearch/multi-agent-research/` 的安装副本（不含 `demo-run/`）；要改技能，先改 `DeepResearch/` 下的源目录，再同步过来；
- 仓库为个人自用，包含工作日志与中间产物，不宜直接当作公开模板引用；
- 示例项目（Dify / Coze / n8n、储能样例）中的数据为演示用途，关键数字请以原始来源为准；
- 沙箱环境若 `github.com` 的 git 通道不可用，可用 `python DeepResearch/tools/gh_push.py --dir .` 通过 GitHub API 推送。

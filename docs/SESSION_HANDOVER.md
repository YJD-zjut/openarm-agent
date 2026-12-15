# OpenArm RUA｜开发会话交接
开发接管时核对私有管理中心最新通知与[科研讨论区](https://github.com/YJD-zjut/RUA-experiments/blob/main/discussions/README.md)。监工按 WORKFLOW 在每轮服务器或真机实验后先归档完整证据并更新管理索引，再按日期、署名和所评版本追加固定报告链接、实测、失败、局限、独立分析与待评议问题。新主题更新首页，推送前检查并发，发布后回读。讨论不自动授权。
更新：2026-12-15（V3.1 真机分支）。本页供开发 Codex 接管工程；不是被测机器人 Agent 的任务提示，不授权任何设备操作。

## 监工快速接管 · D023
先按根 AGENTS.md 查私有管理中心，优先核对最新提交与原始报告。2026-12-15 同步快照为 ff5d607。今天仅维护，未发起实验。下次以最新任务和授权为准。开发角色与被测 Agent 隔离。

|工作|代码锚点|交接边界|
|---|---|---|
|科学家 · 桌面研究|research/v020-local @ 5d5457b|V0.20 A 自主经验学习，B 独立研究持续交互。Harness 0.1 为只读原型。开发集结果不可当盲测。|
|监工 · 服务器|deploy/evorua-s9c-boundary @ 87ded49，deploy/a3-pilot @ 2e56694e|基线归档 a4aa294，仅诊断。A3.0 冻结待部署核验。按 deploy/server/A3.md 查分区、准入及反证。|
|监工 · 真机|feature/rua-v3.1-offline，E4-007 运行 dd39f47|私有归档 23d1d47。单样本，重新核实现场。不得直接把仿真接口、模型或学习结果切到真机。|

两端先查任务归属、远端 SHA、工作树和未提交项。监工独立核查环境、模型、数据隔离、训练可行性、物理证据与成本，发现冲突记录反例并反馈科学家。先固定证据，再按 WORKFLOW 更新索引、看板、状态、相关研究线与变更日志。任务结束写明执行者、版本、证据、失败、未决项和下一授权点。推送前后核对远端，不覆盖并行修改。历史日志按需读取。

## 新会话先读
根目录 AGENTS.md → 本页 → [现场运行手册](REAL_ROBOT_RUNBOOK.md) → [实验交接记录](EXPERIMENT_HANDOVER.md)。按当前任务再读 [V3.1](RUA_V31.md)、[V3.0](RUA_V3.md)、[归档索引](../archive/README.md)，不要默认扫描所有历史日志。盲测中的机器人 Agent 不得读取实验预期、答案或历史场景。开发会话与现场被测会话分开。

真机线：稳定、自主、可重复的真机桌面操作。暂缓 V3.2 架构扩张、Self/World Model、内在动机、长期记忆、认知巩固和学习功能；主动观察是现阶段必要操作能力。保留研发愿景于私有科研仓库，不把它整体注入运行提示。不要为了通过试验把目标坐标、操作顺序或恢复策略写死。


按需阅读：[环境与部署](ENVIRONMENT_AND_DEPLOYMENT.md)、[工具与证据语义](TOOL_AND_EVIDENCE_CONTRACT.md)、[故障与数据归档](TROUBLESHOOTING_AND_DATA.md)。

## 接管时只读检查
在现场工作目录中执行（不启动硬件）：
```bash
pwd
git status --short --branch
git branch --show-current
git rev-parse HEAD
git log -5 --oneline
df -h .
```
当前已知工程根为 /home/yjd/openarm_rua，开发分支 feature/rua-v3.1-offline；离线生产基准 cb65b89c71db3b95047c588e01cb792d14460f1f；V3.0 基准 eb22212080c115d14ff71a15798dfc564ec0903f。文档提交会改变 HEAD，不等于控制代码变更。不要自动 checkout、pull、reset、clean 或覆盖未提交实验数据。现场服务、驱动状态、姿态、负载、待定动作必须重新核实；历史记录从不代表现状。

## 生产架构导航
- Codex 原生会话 → integrations/codex_openarm_mcp → 独立状态、规划与执行服务 → ROS2 Humble / 右臂。默认 profile 不武装。
- 只读 Bridge（127.0.0.1:18765）、D415 胸部固定相机、D435 右腕相机、配对关节/FK；双相机不保证硬同步。
- 通用相对动作、独立夹爪、可选组合抓取；Agent 选择观察、动作、验证、恢复与停止，不强制固定任务图。
- V3.1 新增 segment_many、grasp_geometry、影子碰撞扩展及 action_effect 独立评价；通用候选未经实际路径/接触验收，不能直接执行。
- 旧方块抓取兼容链依赖封存尺寸、附着与释放语义；不允许把任意对象映射到旧 ID。
- generated、baselines、acceptance、results、runtime/services 和现场配置/模型部分未跟踪，普通 clone 不是完整站点。不得统一清理。

## 接管输出与更新责任
新开发会话先输出：当前分支/提交、工作树是否干净、最近实验与下一步、现场状态是否已确认、缺失信息及当前权限范围。若用户未要求操作机器人，只做代码/文档/离线检查。若现场已经运行，优先识别现有服务及待定操作，不重复启动或重放。每轮有实质变化后更新 EXPERIMENT_HANDOVER.md 的最新指针（实际提交、报告、未解决问题、下一任务、现场状态的观测时间），原始报告与失败证据永久保留。操作手册只在现场命令实际核验后更新；不得把猜测写成可运行指令。不要记录凭据、API key、私有地址或认证文件内容。

## 持续维护清单

- 每次接管先区分代码基线、仅文档提交和站外部署。使用 `git status -sb`、`git log -1`、`git diff --stat`。允许联网时先 fetch 和查看上游差异，仅在确认无冲突时快进。不要把现场未跟踪材料纳入批量提交。
- 重要代码变更同一轮记录受影响的工具、单位、拒绝条件、旧版本兼容和回退点。变动服务或依赖时同步记录解释器、WorkingDirectory、ExecStart、验收结果及尚未验证的现场步骤。批准范围变化必须留下明确依据，不从一次实验外推。
- 每次实验包括失败和中断都追加私有原始证据与散列，按[模板](EXPERIMENT_HANDOVER.md)更新最新指针、观测时刻、现场交接和下一步。可复用故障按[排障](TROUBLESHOOTING_AND_DATA.md)补充症状、核查、处置、禁止事项及是否复验。仅文档维护不增加试验次数。
- 交付前逐条确认相对链接和路径，命令区分静态、只读、使能和写入。检查 `git diff --check`、`git diff --cached --name-only` 和暂存差异，核查脱敏、批准边界与未决项。提交后用 `git rev-parse HEAD` 和 `git ls-remote origin refs/heads/feature/rua-v3.1-offline` 比对（换分支时替换引用）。不在文档内预填自身提交 SHA。

当前最先查看[运行手册第 0 和 7 节](REAL_ROBOT_RUNBOOK.md)。正式 launcher 的 CLI 路径已修复，使用 --check 单独检查，保护场景恢复见手册 4.1，已通过隔离回归，生产现场仍待核验。不得因赶实验跳过未武装检查。

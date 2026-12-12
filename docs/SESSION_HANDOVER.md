# OpenArm RUA｜开发会话交接
更新：2026-12-12（V3.1 离线开发版）。本页供开发 Codex 接管工程；不是被测机器人 Agent 的任务提示，不授权任何设备操作。

## 新会话先读
根目录 AGENTS.md → 本页 → [现场运行手册](REAL_ROBOT_RUNBOOK.md) → [实验交接记录](EXPERIMENT_HANDOVER.md)。按当前任务再读 [V3.1](RUA_V31.md)、[V3.0](RUA_V3.md)、[归档索引](../archive/README.md)，不要默认扫描所有历史日志。盲测中的机器人 Agent 不得读取实验预期、答案或历史场景。开发会话与现场被测会话分开。

当前主线：稳定、自主、可重复的真机桌面操作。暂缓 V3.2 架构扩张、Self/World Model、内在动机、长期记忆、认知巩固和学习功能；主动观察是现阶段必要操作能力。保留研发愿景于私有科研仓库，不把它整体注入运行提示。不要为了通过试验把目标坐标、操作顺序或恢复策略写死。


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

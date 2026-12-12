# 环境、部署与路径索引
2026-12-12｜V3.1。供开发者维护，不是现场动作授权。现场命令与启动依赖见 [运行手册](REAL_ROBOT_RUNBOOK.md)。

## 1. 站点分工
学校 ROS2 笔记本负责真实 OpenArm、相机、驱动、规划、执行、RobotBridge 和当前 Codex MCP。台式机的本地模型及仿真是独立科研线，不是当前真机控制前置依赖。除非明确要求，不为切换模型或账号改动现场硬件配置。

| 位置 | 用途与注意事项 |
|---|---|
| /home/yjd/openarm_rua | 当前生产工程根；原 openarm_skill_graph_demo 是历史路径 |
| integrations/codex_openarm_mcp | 当前 MCP 入口与独立 Python 环境 .venv |
| /opt/ros/humble/setup.bash | ROS2 Humble 系统环境；站点工作区 overlay 待本地确认 |
| generated/stage3_gripper_measured_start_v2_20261130 | 封存原位启动部署；核对 manifest，非可删除缓存 |
| config/calibration、config/observation_poses | 标定和观察位注册；不能自动重签或替换 |
| baselines、acceptance、results、runtime/services | 封存基线、验收、证据与现场依赖；部分不在 Git |
| ~/rua-perception/env、~/rua-perception/clipseg | V3 已记录的独立 CLIPSeg 环境和固定权重；实际存在性及版本由现场检查 |
| docs/openarm_history、archive | 旧方案与迁移资料；不直接作为当前执行入口 |
| RUA-experiments（私有） | 实验报告、原始证据、研究路线与理论库；不向被测 Agent 提供历史答案 |

MCP Python、系统 ROS Python 与感知 Python 必须隔离；不要直接在 ROS 系统 Python 或 LeRobot 基础环境中安装替代感知依赖。MCP stdio 使用仓库记录的 -I；ROS 消息回归需要 Humble 环境。V3 感知模型在本地 CPU 进程运行，离线文件依赖见 RUA_V3.md；V3.1 支持同帧批量调用，不代表常驻模型服务。

## 2. 接手时的只读环境检查
```bash
cd /home/yjd/openarm_rua
git status --short --branch
git rev-parse HEAD
df -h .
git worktree list
command -v ros2
command -v codex
integrations/codex_openarm_mcp/.venv/bin/python --version
```
必要时在独立 shell 加载 ROS 环境，按运行手册做静态部署验收。查看服务定义、依赖和环境变量名称时不得输出密钥值或整个 Codex 配置。不要为了修复某个导入错误直接重建现场 venv、覆盖 install/generated 或升级 ROS/驱动。出现路径错误先查迁移后真实路径和现有 service 的 WorkingDirectory/ExecStart。

## 3. 配置分层与禁止覆盖
区分 Git 源码、机器专属部署、标定/控制参数、运行态数据、原始实验证据和认证信息。变更前记录 commit 和真实配置版本；只提交有意修改的文件。未经批准不清理基线、模型、日志或 ROS 构建部署，不自动 git reset/clean/stash/pop，不为消除哈希错误重新计算批准摘要。普通 clone 缺少现场文件时，明确报告而不是启动替代驱动。

## 4. 现场待填
由学校电脑上的开发 Codex 按当前部署核验：ROS overlay 精确路径、有效 ROS_DOMAIN_ID、服务名及各自解释器、CAN 接口与已批准配置、SDK 相机身份、模型/标定文件和完整磁盘需求、当前 Codex profile 的非秘密部分。把可共享且已确认的内容写入对应手册；敏感及机器私有值保存在现场本地文件，记录其路径而非内容。不得凭历史配置猜测当前部署。

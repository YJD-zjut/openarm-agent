# OpenArm 真机运行手册｜现场交接
更新：2026-12-12。状态：远程仓库已核对的部分 + 现场待补齐项。本页是受信任开发者/操作员的运行说明，不是 Agent 的运动授权。遵循根 AGENTS.md；未获得本轮明确授权不得使能、启动/重启可能影响硬件的服务、复位、释放或运动。

## 0. 已确认的站点信息
Ubuntu / ROS2 Humble；工程 /home/yjd/openarm_rua；当前仅右臂受保护操作。D415 胸部和 D435 右腕；相机身份以 SDK 实际枚举、工作标定及哈希匹配为准。RobotBridge 回环 127.0.0.1:18765。控制进程为独立服务，不依附聊天终端。原位启动封存目录 generated/stage3_gripper_measured_start_v2_20261130；历史确认使用 start_measured_gripper.py，具体现场路径、参数和服务调用以当前部署为准。历史 ROS 控制器：joint_state_broadcaster、right_forward_position_controller、right_gripper_controller；历史右硬件 active、左 unconfigured，不代表现状。
资料：[V3 运行边界](RUA_V3.md)、[站点迁移](../archive/README.md)、[历史原位启动与只读链路](../integrations/codex_openarm_mcp/LIVE_20261201.md)。

## 1. 先检查，不要盲目重启
经操作员确认场地、急停、支撑/负载状态、物体与人员位置，以及本轮实验范围；检查磁盘、工程版本和正在运行的任务。以下为只读查询示例，不发送 CAN 帧、不改变服务状态：
```bash
cd /home/yjd/openarm_rua
git status --short --branch
df -h .
ip -details link show type can
systemctl --user list-units --type=service --all --no-pager
systemctl --user list-unit-files --type=service --no-pager
ss -ltn
```
使用当前站点已有 ROS 环境查询节点、控制器、关节状态；不要在 ROS 诊断中自行发布话题、发送 action 或切换控制器。已运行且健康的组件不重复启动。若机械臂是否受力/持物、保持参考或待定操作不清楚，阻止新执行。

## 2. 冷启动依赖顺序（现场命令待核验）
下表是启动依赖与准入检查，不是可直接执行的一键脚本。历史 Bridge 可以先于驱动返回 RGB，但配对 RGB-D 依赖新鲜关节。现场已有经验证顺序优先，不随意调整。
| 顺序 | 组件 | 通过条件 / 操作要求 |
|---|---|---|
| 0 | 现场安全与静态检查 | 操作员授权、急停可用、支撑/负载已确认、无冲突任务 |
| 1 | CAN 链路 | 按本站已批准 CAN-FD 接口及参数启用；接口、状态及配置匹配；不使用历史工作区猜测参数 |
| 2 | ROS2/封存驱动及原位保持 | 核验封存配置、库、重力模型、标定及源哈希；按已批准的实测关节和夹爪位置保持流程启动，不能用回零替代；仅右臂 |
| 3 | 控制器与状态 | 核对实际右臂、夹爪、关节反馈与保持参考；遵守现有启动稳定检查；无异常后进入下一步 |
| 4 | MoveIt/状态及执行服务 | 核验实际模型、场景、支架、桌面、版本和服务健康；保持现有碰撞矩阵；独立服务，不由聊天拥有 |
| 5 | 相机与 RobotBridge | 校验相机身份、双 RGB、深度、内参、时间/关节配对、新鲜 FK；只读且仅回环监听 |
| 6 | Codex MCP 只读 | 核对 profile、实际注册工具、adapter 与 Bridge 状态，读取新观测；不把 adapter ready 当成机器人可执行 |
| 7 | 已授权实验入口 | 当前范围、保持参考、观测及安全条件全部通过，才按已验证 launcher 启动独立实验会话 |
| 8 | 运行与收尾 | 持续记录操作 ID、回执和真实反馈；结束后由现场人员按已批准流程确认保持/安全停机状态，不盲目关闭受力驱动 |

## 3. 已从当前仓库验证的命令
静态检查（不启动设备）：
```bash
cd /home/yjd/openarm_rua/integrations/codex_openarm_mcp
source /opt/ros/humble/setup.bash
.venv/bin/python -I offline/check_deployment.py
bash offline/test_rua.sh
.venv/bin/python -I offline/profile_smoke.py --text
```
健康检查（仅已有 Bridge，不启动服务）：
```bash
curl --noproxy '*' --max-time 5 -fsS http://127.0.0.1:18765/health
```
只读 Scene Engine MCP stdio（需要已有 Bridge，不是 shell 中交互式命令；供 MCP 客户端配置）：
```bash
.venv/bin/python -I -m openarm_mcp.server --bridge --scene
```
默认 Codex OpenArm Profile 保持不武装。当前 launcher 的真实路径是 integrations/codex_openarm_mcp/bin/openarm-experiment；源码明确不启动 ROS 或硬件，并使用 native Codex、禁用 shell_tool、显式启用受保护 MCP 工具。仅在本轮已获得现场执行授权且上述检查全部通过时使用：
```bash
cd /home/yjd/openarm_rua
integrations/codex_openarm_mcp/bin/openarm-experiment --confirmed --experiment-id <本轮持久唯一ID>
```
上述尖括号为占位符，必须替换。默认 tmux 会话 openarm-aplus；使用前识别是否有旧会话及未完成操作，不盲目附着/复用。不要默认加 --arrival-5mm-approved（仅本轮明确批准才可用）。参见 [launcher 源码](../integrations/codex_openarm_mcp/bin/openarm-experiment)。

## 4. 现场 Codex 必须补齐的具体命令
远程无法读取现场未跟踪的 runtime/services、generated、用户 systemd 单元及当前 CAN 配置。本节不得猜测。由学校电脑的开发 Codex 在不操作硬件情况下检查现有文件和已验收记录：
| 字段 | 状态 |
|---|---|
| CAN 实际接口、CAN-FD bitrate/dbitrate、启用脚本/命令、状态检查和恢复 | 待现场核对 |
| 原位保持脚本真实路径、工作目录、环境、参数、服务名、预检与保持验收 | 待现场核对 |
| ROS workspace/setup.bash 链、ROS_DOMAIN_ID、驱动/控制器服务精确依赖 | 待现场核对 |
| MoveIt 服务、状态/执行服务、RobotBridge 服务精确名称及启动顺序 | 待现场核对 |
| 已运行状态辨别、启动失败分流、安全停机/异常恢复及人工介入 | 待现场核对 |
| Codex profile/MCP 实际路径与实验 launcher 本地可用性 | 已核对远程源码，现场待复核 |
可读取现有 systemd 定义、脚本和历史成功启动日志，核实 ExecStart、WorkingDirectory、After/Requires/Wants、环境文件路径和当前配置；不输出凭据，不执行 start/restart/enable/disable 或修改配置。若历史命令与当前部署冲突，以当前已验收配置和操作者确认优先。无法确认则保留待核，不通过试错启动。填写每项：命令、顺序、前置条件、预期输出、失败怎么办、来源文件/验收时间、是否真的现场验证。含敏感参数的本地专用补充应保留在未跟踪文件中，不能提交公开仓库。

## 5. 异常分流
| 现象 | 先判断 |
|---|---|
| CAN 不在线或报错 | 只读核对接口、连接及当前配置；禁止擅自重配/发送帧 |
| 驱动状态不明、关节不新鲜 | 不执行；核对原位保持、控制器和独立服务 |
| Bridge 无响应 | 区分服务未运行、相机故障与关节缺失；不重启保持驱动来修复观测问题 |
| MCP 只有自检工具 | 检查实际 profile 与注册；不得以裸 ROS/CAN 绕过 |
| MoveIt 超时或碰撞 | 可行性未知；保留证据，不放宽保护 |
| 执行异常、回执丢失或会话断开 | 可能部分运动；查操作状态、实测保持参考、现场确认；不自动重试/重放 |
| 夹爪闭合但持物未知 | 不能推断抓取成功；继续获取安全证据 |
若人员/设备处于危险状态，现场人员依已有急停及安全规程处理，聊天不能替代急停。未知执行须先完成状态协调，禁止并行新动作。

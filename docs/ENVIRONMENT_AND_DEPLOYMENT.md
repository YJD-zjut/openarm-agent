# 环境、部署与路径索引
2026-12-12｜V3.1。供开发者维护，不是现场动作授权。现场命令与启动依赖见 [运行手册](REAL_ROBOT_RUNBOOK.md)。

## 2026-12-15 分支与环境核对
代码默认 master 仍为 V1。用 git fetch origin、git worktree list、git status -sb 和 git rev-parse HEAD 对照会话交接表。真机保留原目录，研究及冻结版本使用独立工作树。服务器根目录下 code 为检出目录，releases 为按完整 SHA 隔离的运行版本，experiments-lite 为稀疏归档。code 的 HEAD 不能证明实验实际使用的版本，应交叉核对运行 commit 与归档校验和。不要把稀疏目录缺文件当成远端缺失。站点连接细节只存本地。

## 1. 站点分工
学校 ROS2 笔记本负责真实 OpenArm、相机、驱动、规划、执行、RobotBridge 和当前 Codex MCP。台式机的本地模型及仿真是独立科研线，不是当前真机控制前置依赖。除非明确要求，不为切换模型或账号改动现场硬件配置。

| 位置 | 用途与注意事项 |
|---|---|
| /home/yjd/openarm_rua | 当前生产工程根；原 openarm_skill_graph_demo 是历史路径 |
| integrations/codex_openarm_mcp | 当前 MCP 入口与独立 Python 环境 .venv |
| /opt/ros/humble/setup.bash | ROS2 Humble 系统环境；overlay 为 ~/openarm_ws/install/setup.bash |
| generated/stage3_gripper_measured_start_v2_20261130 | 封存原位启动部署；核对 manifest，非可删除缓存 |
| config/calibration、config/observation_poses | 标定和观察位注册；不能自动重签或替换 |
| baselines、results、适配器内的 acceptance 和 runtime/services | 封存基线、验收、证据与现场依赖；部分不在 Git |
| ~/rua-perception/env、~/rua-perception/clipseg | V3 已记录的独立 CLIPSeg 环境和固定权重；目录存在，实测权重摘要与 worker 固定值一致 |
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

## 4. 2026-12-12 学校站静态清单

Ubuntu 22.04.5 LTS。以下 A 表示工程根下 integrations/codex_openarm_mcp。家目录仅在本站解释，禁止把配置全文、设备序列号、凭据和私有网络配置粘贴进仓库。

| 层 | 位置与依赖 |
|---|---|
| ROS | /opt/ros/humble → ~/openarm_ws/install/setup.bash → PYTHONPATH 前置 ~/openarm_ws/.pydeps。系统 /usr/bin/python3 为 3.10.12。~/ros2_ws、~/openarm_official、~/openarm_sdk 等邻近目录未见于五个核心服务加载链，不能直接叠加 |
| 运动模型 | generated/v10_bimanual_stock_gravity.urdf 同时用于重力和规划。MoveIt 配置包 openarm_bimanual_moveit_config 的安装 config 链接到 ~/openarm_ws/src/openarm_ros2/openarm_bimanual_moveit_config/config，含 openarm_bimanual.srdf。sensors_3d.yaml 仍有 /head_mount_kinect/depth_registered/image_raw 占位，不能据此声称实时 OctoMap 已启用 |
| 硬件封存 | generated/stage3_gripper_measured_start_v2_20261130 下 staging/manifest.json、staging/right_hand_unconfigured.yaml、install/openarm_hardware/lib/libopenarm_hardware.so 和 manifest 的源文件。另保留 generated/retained_jtc_repair_20261129/controller_override.yaml 和 install/lib/libopenarm_retained_jtc.so。不能换普通 overlay 的同名包 |
| 当前现场状态 | generated/j4_terminal_test/last_cartesian_state.json、A/runtime/general_operation.json、A/runtime/skills、A/runtime/evidence、A/runtime/preparation、logs 下请求占用记录。状态与具体驱动及操作绑定，存在不等于当前有效 |
| 工作标定 | A/working_calibration.json 标识 working_calibration_20261210，限安装未变化的受监督实验，外参未独立验证。核对 source_files_sha256 中 URDF、results/EASG-E03/new_handeye_20261127/candidate_hand.yaml、双相机板结果和 pair_0/d435.json。grasp_preview.py 从 baselines/20261130_agent_grasp_lift_v1/snapshot/project 封存副本计算 FK 和外参。保留两套来源，不能仅凭 config/calibration 文件名选最新值 |
| 场景与示教 | config/scene/measured_20261130.json 保护桌面和腕部支架。config/observation_poses/default.json 指向 taught_20261202_170108/pose.json 及模型散列。自由视角不能充当示教位 |
| MCP 和感知 | A/.venv 与 ~/rua-perception/env 的 python 均解析至 ~/miniforge3/envs/lerobot-py312/bin/python3.12，实测 3.12.13。入口及 site-packages 分离，勿绕过 venv。~/rua-perception/clipseg 保留 model.safetensors、处理器、词表和配置。A/perception_worker/clipseg.py 使用本地 CPU，权重 SHA-256 比对通过。FoundationPose Docker、Ollama、台式机研究模型不在此链 |
| 实验资料 | ~/RUA-experiments 主工作树和 ~/RUA-v3-review 稀疏工作树分开，后者持有 V3.1 报告。公开代码仓库只写可共享结论和指针 |

### 服务所有权

本机 ~/.config/systemd/user/openarm-{driver,startup,observer,moveit,bridge}.service 分别执行 /bin/bash 加 A/runtime/services 下同名短脚本（如 driver.sh）。这五个单元均 static、Restart=no、KillSignal=SIGINT、KillMode=control-group、TimeoutStopSec=15、SendSIGKILL=no。startup 为 oneshot，其余为 exec。后四项均仅 After=openarm-driver.service。日志追加写入 logs/persistent_runtime_20261202 下同名 .log，历史目录名不代表最后启动时间。服务脚本目录在当前 Git 跟踪文件数为零，需单独受控备份。

observer 写 /dev/shm/openarm_mcp_joint_observations.json，检查 writer_pid、messages 最新时间与关节完整性。bridge 直接使用相机 SDK 和关节观测。实际基础动作由 A/execution_worker/runner.py 按请求启动系统 Python worker，preparation_environment 加载 Humble 和 openarm_ws。不能假定有常驻执行服务。A/planning_worker 的隔离检查与生产 move_group 区分。其余历史 openarm-agent、baseline、program-assisted、taught、trial 等单元不属于冷启动清单，不能通配启动。

### CLI 与 profile

本站 ~/.codex/openarm.config.toml 静态配置为 gpt-6.3-astra，MCP 使用适配器 .venv 和未武装参数。系统 /usr/bin/codex 指向系统 npm 的 Codex JS，包版本 0.177.3。旧 ~/.npm-global/bin/codex 已缺失，正式 launcher 已改为 /usr/bin/codex，tmux 子命令使用绝对脚本路径。~/.local/bin/openarm-session 包装本地 tmux -L openarm，所需二进制和本地库存在。运行 A/bin/openarm-experiment --check，先由实际 CLI 的 mcp get 核对 openarm_readonly 配置，再由 profile_smoke.py 直连未武装 stdio。模型名称来自 profile 文件。历史 agent.sh 不作为正式入口。

### 复核和容量

本轮只运行无设备访问的 check_deployment.py，配置、插件、重力模型、封存源码、工作标定来源及示教记录散列通过。另两条为后续离线回归，未在本轮执行。

```bash
cd "$HOME/openarm_rua/integrations/codex_openarm_mcp" || exit 1
.venv/bin/python -I -B offline/check_deployment.py
(source /opt/ros/humble/setup.bash && bash offline/test_rua.sh)
.venv/bin/python -I offline/profile_smoke.py --text
```

现场 du -sh 样本为 logs 12G、results 3.8G、A/runtime 1.7G、generated 858M、baselines 837M、CLIPSeg 577M。只表示目录占用，不含全部工作区、依赖或新实验余量。完整重建空间、现场 SDK 实际身份、运行中的 ROS 域及挂载未核验。

独立保护场景检查使用系统 Python、普通 ROS overlay、config/scene/measured_20261130.json、其 robot_model 与 source 指向的 logs/agent_lift_20261130_01/scene_readback.json 等文件。保留原始散列来源，不能只复制配置或自行更新批准摘要。生产服务名与隔离命名空间见[手册 4.1](REAL_ROBOT_RUNBOOK.md)。

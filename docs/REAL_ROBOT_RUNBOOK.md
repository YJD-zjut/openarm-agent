# OpenArm RUA V3.1 现场运行手册

2026-12-12，学校站，开发者和现场操作员使用。仅记录命令，阅读本文不构成授权。受 [AGENTS.md](../AGENTS.md) 全部约束。不要整页粘贴执行。

**当前不能声明可从关机状态直接跑通。** 本轮未启动设备。正式 launcher 已改用 /usr/bin/codex，未武装配置检查通过。保护场景独立恢复已通过隔离 MoveIt 回归，生产读回及停机流程仍待核验。若目标是完整实验，应先解决这些阻塞，再考虑上电。不得用系统 CLI 直接拼装武装参数。

| 证据 | 已知内容 |
|---|---|
| 现场只读，12 月 12 日 18:50–18:54（UTC+8） | 两路 CAN 均 DOWN / STOPPED、MTU 16、队列 10。五个核心用户服务均 inactive，NeedDaemonReload=no。没有据此判定断电、电机状态、姿态、夹持或场地安全 |
| 迁移前历史 | 12 月 8、9 日会话记录有 driver → startup → 其余服务命令。12 月 9 日 startup.log 记录初始参考绑定与 JTC 加载。12 月 10 日 18:56:41 启动目录含独立保持结果，不能据此认定当次使用了同一 systemd 单元 |
| 迁移后静态 | 已查本机用户单元、脚本、封存清单、启动器和文件散列。下文成功判据用于下次现场核验。未做迁移后的整链启动测试 |

## 0　判断冷启动还是接管

同一站点用户，Bash。以下变量用于本页所有代码块，换终端须重新定义。各服务工作目录均为工程根，使用用户级 systemd，勿用 sudo systemctl 启动。

```bash
R="$HOME/openarm_rua"
A="$R/integrations/codex_openarm_mcp"
S="$A/runtime/services"
L="$R/logs/persistent_runtime_20261202"
cd "$R" || exit 1
git status --short --branch
git rev-parse HEAD
df -h .
ip -details -statistics link show type can
systemctl --user list-units --all 'openarm*' 'rua*' --no-pager
systemctl --user list-unit-files 'openarm*' --no-pager
systemctl --user show openarm-{driver,startup,observer,moveit,bridge}.service -p Id -p ActiveState -p SubState -p MainPID -p Result -p NeedDaemonReload
pgrep -af '^/opt/ros/[^/]+/lib/controller_manager/ros2_control_node( |$)'
pgrep -ax move_group
"$HOME/.local/bin/openarm-session" list-sessions
"$A/bin/openarm-experiment" --check
"$A/.venv/bin/python" -I -B "$A/offline/check_deployment.py"
```

Linux 短进程名可能截断，需核查完整命令和进程归属。tmux 无会话可能返回非零。检查独立进程、旧执行包、操作回执和在场人员反馈。任何组件仍工作、负载不清或存在未知操作，转第 8 节。不可只据 systemd 或空进程表判定可冷启。静态检查应输出 `Static files verified`，失败见[排障](TROUBLESHOOTING_AND_DATA.md)。

冷启须由现场人员确认授权范围、急停可用、机械支撑、夹爪和负载、线缆、周围净空、已审核低位起姿、相机安装及供电条件。电源和急停的具体物理操作按现场规程，未从代码推定。任何不符即停在当前关口。

## 1　CAN-FD 链路（会改变接口）

只有确认两路均可中断、无驱动或其他总线使用者、已获现场授权且为冷态时，才可在工程根使用现有脚本。脚本会对两路先 down 再配置和 up，需要本地 sudo。不是电机激活。热接管禁用。

```bash
bash scripts/prepare_can_delivery_interfaces.sh --apply
ip -details -statistics link show can0
ip -details -statistics link show can1
```

[配置脚本](../scripts/prepare_can_delivery_interfaces.sh) 对每路执行的参数为 `ip link set dev "$interface" type can bitrate 1000000 dbitrate 5000000 fd on` 和 `ip link set dev "$interface" txqueuelen 32`。此处是参数说明，不另执行。封存 XML 指定右 can0、左 can1，驱动要求两路就绪，但仅准右臂激活。应见 CAN-FD ready，两路 UP、FD、MTU 72、队列 32、仲裁 1 Mbit/s、数据 5 Mbit/s，核查错误计数和总线状态。任一路缺失、BUS-OFF、错误增长或中途失败，视作部分配置，停止并请现场核查供电、接线、接口映射。不要自动重配或反复上电。历史弹窗的 success 文件不能替代当前检查。

## 2　ROS 2 环境与驱动装载

独立诊断 shell 从工程根开始。服务自行加载环境，不继承当前终端 export。确认诊断端和用户管理器的 ROS 域、RMW 和网络作用域一致。本次五个脚本未指定域，用户管理器未显示 ROS_DOMAIN_ID，运行进程有效域待核，禁止沿用隔离测试的 73。

```bash
source /opt/ros/humble/setup.bash
source "$HOME/openarm_ws/install/setup.bash"
export PYTHONPATH="$HOME/openarm_ws/.pydeps:${PYTHONPATH:-}"
command -v ros2
ros2 pkg prefix openarm_bimanual_moveit_config
```

driver.sh 和 startup.sh 还按以下顺序前置封存库。仅在诊断子 shell 核对，勿污染 MoveIt、Bridge 或 MCP。

```bash
(
  H="$R/generated/stage3_gripper_measured_start_v2_20261130/install/openarm_hardware"
  J="$R/generated/retained_jtc_repair_20261129/install"
  export AMENT_PREFIX_PATH="$H:$J:${AMENT_PREFIX_PATH:-}"
  export LD_LIBRARY_PATH="$H/lib:$J/lib:${LD_LIBRARY_PATH:-}"
  ros2 pkg prefix openarm_hardware
)
```

应解析到 H。若指向普通 workspace 包、摘要不同、存在另一驱动或 Python 断言被禁用，不启动。通过后仅启动一次：

```bash
systemctl --user start openarm-driver.service
systemctl --user status openarm-driver.service --no-pager
tail -n 40 "$L/driver.log"
ros2 control list_hardware_components
ros2 control list_controllers
```

driver.sh → `ros2 launch "$R/scripts/stage3_measured_gripper_unconfigured.launch.py"`。检查[启动定义](../scripts/stage3_measured_gripper_unconfigured.launch.py)的插件、配置、重力模型、源码哈希和 return_to_zero_on_activate=false。应仅有一个对应驱动，两侧 hardware 均 unconfigured，控制器列表为空。服务 active 不能证明硬件状态。异常时查日志、库前缀和控制器归属，勿追加另一个 launch。

## 3　一次性原位保持和控制器（会实际使能）

仅在第 2 节状态完全匹配且现场允许右臂和夹爪使能时：

```bash
systemctl --user start openarm-startup.service
systemctl --user show openarm-startup.service -p Result -p ExecMainStatus -p ActiveState
tail -n 45 "$L/startup.log"
ros2 control list_hardware_components
ros2 control list_controllers
ros2 topic echo /joint_states --once
```

startup.sh → /usr/bin/python3 运行 startup_once.py，最多 50 轮、每轮间隔 0.2 s 查找唯一映射封存库的进程，再调用 [start_measured_gripper.py](../scripts/start_measured_gripper.py)。不要另跑 Python 入口。oneshot 成功后可为 inactive，二次 start 会重做激活。该等待只判断库装载。

1. [启动验证器](../scripts/validate_stage3_measured_gripper_startup.py)检查右臂 inactive 时实测反馈、起姿、驱动目标同步和夹爪反馈，再右侧激活并检查约 14 s 保持。原位保持会产生控制输出。起姿不符、超时或反馈缺失，禁止重试或用回零替代。
2. [startup 实现](../scripts/j4_terminal_test.py)依次加载 joint_state_broadcaster、right_forward_position_controller、right_gripper_controller，执行独立 10 s 静态检查。应见 STARTUP_PASS 和 CARTESIAN_START_STATE_READY。**忽略历史打印的“接着执行 --test”**，它不属于启动流程。
3. 新驱动绑定 generated/j4_terminal_test/last_cartesian_state.json，原参考归档。检查本轮 logs/measured_gripper_startup_*/startup_summary.json、startup_hold/outcome.json、cartesian_startup_state.json 和对应 logs/stage3_recovery_hold_*/result.json，确认 startup_pass、static_watch_passed、hold_feedback_gate_passed 均为真，驱动 PID、时间与参考一致。
4. 包装器仅在缺少 JTC 时调用 `ros2 run controller_manager spawner right_joint_trajectory_controller --inactive`。不手工重复加载。最终右硬件 active，左 unconfigured，前三控制器 active，JTC inactive。新鲜关节应覆盖七个右臂关节及夹爪，单条部分消息不能验收。检查实际稳定性和持物状态。任一失败可能已使能，转第 8 节。

## 4　MoveIt 和保护场景

原位保持已验收，工程根、普通 ROS overlay。用户服务间只有 After 排序，未配置 Requires/Wants 自动拉起依赖。以下每个服务都要独立验收。

```bash
systemctl --user start openarm-moveit.service
tail -n 40 "$L/moveit.log"
ros2 node list
ros2 service list
ros2 action list
```

moveit.sh → [moveit_execution_preview.launch.py](../scripts/moveit_execution_preview.launch.py)。虽名 preview，allow_trajectory_execution 为真。预期 move_group、/move_action、/check_state_validity、/get_planning_scene、/apply_planning_scene 可见。服务名可见不证明几何正确。核对当前模型、TF、桌面 front_table、附着的 right_d435_bracket_envelope、已有载荷和允许碰撞矩阵。以 config/scene/measured_20261130.json 和 src/scene/manager.py 的 _check_protected 为依据，须有本轮读回证据。

**缺失即阻塞。** 当前 launch 未证明自动装入保护物。历史 setup_planning_20261203.sh 会重复创建 JTC，restore_protected_scene_20261203.py 会写场景并写死旧验收目录。二者均不得作为当前默认步骤。基础动作 basic_actions.py 只检查保护物。task_preparation.py 中 move_to_observation_pose 准备分支会补写缺少的 ID 并回读，但该分支还做任务规划，不是只读探针，不能将它强制插入任务。独立恢复见下节。不得通过删除保护物或影子占据替代解决。

### 4.1　独立核验和缺失项恢复

在第 2 节普通 ROS 环境、工程根下，确认目标为本站生产 move_group，服务提供者唯一、模型及域正确。先运行默认只读检查。它只向 MoveIt 请求场景，在本地保存证据。

```bash
/usr/bin/python3 -B scripts/check_protected_scene.py
```

- verified 且 maintenance_pending=false 表示两个保护物匹配。仍需核对实际负载、场景与授权，不能凭此判定可运动。
- missing 返回非零码，核对 missing_before 是否确为冷启动缺失。blocked、模型或配置错误、重复身份、位置或几何冲突、服务失败等均先停下排查。不能用自动重试或删除物体恢复。
- 仅在现场明确允许写生产碰撞场景、机器人处于已确认的静止保持、没有载荷、执行、规划、未决操作或其他场景写者时，才可用下一条命令。正式实验会话尚未启动。不要把此命令放进启动脚本或 Agent 工具。

```bash
/usr/bin/python3 -B scripts/check_protected_scene.py --restore-missing --confirmed-idle
```

预期 restored、acknowledged=true、maintenance_pending=false，或完全匹配时 verified、apply_attempted=false。随后再次单独运行默认检查，确认 verified。仅补缺项，绝不以恢复为由重建其他几何、改 ACM、启动 JTC 或移动机械臂。任何恢复后重新准备相关规划，禁止复用旧包。

[入口](../scripts/check_protected_scene.py) 和 [核验逻辑](../src/scene/protected.py) 使用固定配置摘要、来源记录及 URDF 哈希。写前复读，最多一次 ADD diff，写后核对保护物及其他物体、ACM、padding、scale 和占据数据。MoveIt 不提供此流程的跨客户端原子比较交换。本地锁不能约束独立 ROS 写者、旧版本 MCP 或外部进程。出现 reconcile_required 或遗留维护标记时只允许读回与人工协调，详见[排障](TROUBLESHOOTING_AND_DATA.md)。无自动清锁。

隔离回归只在适配器目录运行 `bash offline/private_scene.sh --protected`，使用 localhost 域 73 专用服务及独立证据目录。此项不能证明生产环境已验收。

## 5　关节旁路、相机和 RobotBridge

状态服务独立订阅 /joint_states。Bridge 自行打开相机，无需另启占用设备的相机节点。先确认安装、SDK 身份与工作标定一致。分别执行并检查：

```bash
systemctl --user start openarm-observer.service
systemctl --user status openarm-observer.service --no-pager
stat /dev/shm/openarm_mcp_joint_observations.json
systemctl --user start openarm-bridge.service
tail -n 30 "$L/bridge.log"
curl --noproxy '*' --max-time 5 -fsS http://127.0.0.1:18765/health
```

observer.sh → state_sidecar/joint_observer.py，核对共享文件时间和最新样本持续更新，旧文件或空队列不算成功。bridge.sh → /usr/bin/python3 scripts/run_readonly_robot_bridge.py，选项为 --persistent-camera、--wrist-rgbd、--global-camera-serial（值取本机定义）、--global-rgbd。健康应返回 mode=read_only、joint_state_fresh=true。还需通过 MCP 新快照验证 D415 全局及 D435 腕部的 RGB、深度、时间域、内参、状态配对和 FK。仅 HTTP 200 不够。无帧先区分设备占用、序列号、状态缺失和时钟，勿重启驱动。

## 6　MCP 只读验收

独立终端，勿继承私域。stdio 由客户端管理，不是交互式 shell。以下是本站未武装 profile 的服务器参数，可在工程根核对：

```bash
"$A/.venv/bin/python" -I -B -m openarm_mcp.server --bridge --skills --replay --grasp-preview --skill-execution
```

通过客户端调用 get_adapter_status、get_adapter_capabilities、get_robot_snapshot，核对实际工具和未武装状态、当前来源、两台相机新 revision。只读场景子集可用同一解释器加 `-I -B -m openarm_mcp.server --bridge --scene`。不使用回放作为现场依据。若只有自检工具，检查 profile、解释器、Bridge 和实际注册。离线 schema 回归见[部署说明](ENVIRONMENT_AND_DEPLOYMENT.md)。

## 7　正式实验会话（需独立授权）

启动前核对本轮独立授权、急停、负载、保持状态、场景回读、现场监护、无旧任务和唯一实验 ID。先单独运行 `"$A/bin/openarm-experiment" --check`，确认 CLI、profile 模型值、白名单和三组未武装 schema 检查通过。该选项不进入 tmux，不能与其他参数混用，不验证推理或武装会话。当前仅记录预期调用格式，禁止跳过前置条件。

```bash
cd "$HOME/openarm_rua" || exit 1
integrations/codex_openarm_mcp/bin/openarm-experiment --confirmed --experiment-id "${TRIAL_ID:?请先指定本轮唯一实验目录ID}"
```

[launcher](../integrations/codex_openarm_mcp/bin/openarm-experiment) 不启动机器人。ID 首位为英文字母或数字，其后只允许英文字母、数字、下划线、点、连字符，总长 1–80。tmux 外使用 openarm-session 的专用 socket，new-session -A 可能附着到旧 openarm-aplus，不能据此认定 ID 已切换。tmux 内直接进入当前终端。预期 Codex --profile openarm、禁用 shell_tool、启用 guarded MCP 和 robot-actions，检查实际模型、工具和授权。默认 3 mm，--arrival-5mm-approved 仅本轮单独明确批准才可在 ID 后使用。旧 openarm-agent.service 不等同正式 launcher。

## 8　热接管、中断和停机

- 仅会话断开时先执行第 0 节只读查询。核实 socket 和实验 ID 后，可用 `~/.local/bin/openarm-session attach -t openarm-aplus` 回到原会话，Ctrl+b 再 d 仅分离。不要新开重复任务。Linger=no，注销、重启或关机不保证用户服务存活。
- 先查原 get_operation_status、操作编号、attempt_id、bundle、回执、夹持及释放证据、驱动 PID 和实际保持参考。热态控制器可能已交接，不能强制恢复冷启组合。状态查询失败、pending、unknown、取消未确认、参考不连续或负载未知都阻止新动作。禁止重放、清标记、手工改控制器或盲目 restart。
- 正常结束先停止提交新操作，确认无在途任务、保存前后证据、核实负载与支撑，由现场人员确认是继续受监护保持还是按批准规程卸载停机。受力状态不得直接关驱动、断 CAN、注销或断电。紧急危险由现场人员按已批准急停规程处置，不能等待聊天反馈。
- 未找到迁移后已验收的卸载、去使能、断电和服务停机顺序，故不提供推测的 stop 指令。完成现场规程后复核服务、进程、接口、实物和最终反馈，记录停止时间、异常及未决风险。driver.log 的 cleanly 或总线 DOWN 单独均不证明安全卸载。

## 9　每次维护的核验索引

核查具体服务时把下列变量设置为五个短名之一。命令仅查看单元元数据和脚本语法，不会启动服务。日志及实际命令行仅在本地查看，勿直接公开。

```bash
component=driver
systemctl --user show "openarm-$component.service" -p FragmentPath -p DropInPaths -p Type -p WorkingDirectory -p After -p Requires -p Wants -p Restart -p KillSignal -p TimeoutStopUSec -p SendSIGKILL
bash -n "$S/$component.sh"
stat "$L/$component.log"
```

| 核查对象 | 现场依据与限制 |
|---|---|
| 总线 | driver launch 的两路断言、封存 staging/right_hand_unconfigured.yaml 内的 can_interface、历史 can_init_popup_20261203.sh 和同名 .status。只能证明参数一致和旧弹窗留有 success，未证明本轮已配好 |
| 驱动及保持 | logs/measured_gripper_startup_20261210_185641 和 logs/stage3_recovery_hold_20261210_185641 中三项门通过。12 月 10 日记录路径仍含迁移前根名。历史 startup.log 末次成功日期为 12 月 9 日，不能用它给次日启动归因 |
| 无运动的环境检查 | A/offline/check_deployment.py 会读文件校验哈希，不加载硬件。它不检验实际相机安装、手持负载、现场总线、CLI、全部 JTC 部署或运行服务 |
| 现场验收 | 记录启动和停止的本地时刻、对应日志区段、当前 PID/参考、四个控制器、两侧硬件、负载、场景读回、两路快照、实际工具与任务 ID。缺项列为未知，并写回[实验交接](EXPERIMENT_HANDOVER.md) |

12 月 12 日启动中断后，start_measured_gripper.py 已增加使能前 sealed_files 检查，保留原被动检查。用修复前清单回放确认拒绝，现清单通过。该改动仅影响下一次正常启动，不能在 active 驱动上重跑 startup。

### 12 月 12 日 19:38 现场增补（覆盖前文未验证状态）

Live 01 首次记录到迁移后右臂空载自然下垂、现场监护、无任务在途且保持目标与本次使能前记录一致时，用户明确授权关闭驱动。在其他服务均未运行的条件下，执行一次 `systemctl --user stop openarm-driver.service`。本机 SIGINT 正常退出，控制器关闭、硬件 deactivate、右臂七轴及夹爪末次反馈状态码全部为 0，服务 inactive/success。证据见私有 live_validation_01/e1_001/stop。仅此工况，不能外推至抬臂、持物、动作中或异常退出。旧编码器单次脚本未使用。未断电或关闭 CAN。

19:38:44 已按第 2–5 节通过新驱动启动、原位保持及参考绑定。生产 MoveIt 首读缺桌面和 D435 支架，经独立补缺、确认及只读复查得到 verified。Bridge 双路八项 MCP 读取通过。历史验收不能替代下次现场检查。驱动日志有 FIFO 调度权限警告。

## 独立仿真服务器

学校服务器仅用于离线仿真，见[部署指南](../deploy/server/SERVER_DEPLOYMENT_GUIDE.md)。该入口不连接设备、不改变真机授权与启动方式。

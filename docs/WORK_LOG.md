# OpenArm Skill Graph 工作日志

本文档用于按日期记录当天推进内容、关键结论、遗留问题和下一步计划。后续工作继续在本文件顶部追加新日期条目。

## 2026-09-20 Local ATTACH Leader-Follower 真机执行接入

### 完成

- 新增 `src/teleop/right_arm_servo.py`，将相对 XYZ 映射目标通过已有数值 Jacobian servo 转成右臂短时 JointTrajectory 命令。
- `scripts/leader_follower_teleop.py` 新增 `--execute`。未指定时维持 dry-run 且不创建命令 publisher；真机模式启动后仍需 `S` 建立参考位姿、`SPACE` 才启用跟随。
- SPACE 冻结、R clutch、越界/跟踪误差/异常暂停、Q/ESC 退出时停止 follower 并发送保持轨迹；执行期间不切换控制器。右臂 TCP 跟踪误差阈值 35mm；workspace 拒绝立即暂停；目标步长 0.5mm/cycle（30Hz下对应最高15mm/s，与伺服平移速度上限匹配）。
- 补充执行参数和 `docs/COMMANDS.md` 真机命令。腕部图像录制episode metadata区分 `execute` 与 `dry_run`。

### 验证与限制

- `py_compile` 通过；teleop 核心、控制器状态、映射和 servo 测试共 `15 passed`。
- 控制链复用了项目已有 Cartesian-servo controller 配置和 Jacobian servo，但当前运行容器无法访问实体 ROS 2 网络，因此未由 Codex 启动真机或验证运动方向/跟踪性能。
- 首次真机运行必须在无负载、无障碍、右臂高于桌面的自由空间进行。按 `SPACE` 启动后由操作者确认方向；不符合预期时按 `SPACE` 冻结或使用急停。本入口不开放旋转跟随。
- 首次现场启动在按 Space 切换控制器后报 `leader/follower joint state is stale`。原因是同步 `ros2 control` 子进程占用主循环期间没有处理 `/joint_states`；改为独立 `SingleThreadedExecutor` 线程持续spin，主循环只做状态新鲜度检查。核心测试仍为 `13 passed`。
- 真机现场报告 `right_joint_trajectory_controller` inactive。只读查询确认：普通右臂 JTC inactive，而 `right_cartesian_servo_controller` active；控制器列表带 ANSI 颜色码。程序现剥离颜色码，在两者中检查唯一 active 控制器，并向其 trajectory topic 发布，不再错误假设普通 JTC active或切换控制器。新增颜色状态解析单元测试。
- 现场试运行的实际 TCP 跟踪误差达到 35.6mm 后触发保护暂停；controller log 明确记录 joint 4 速度误差 `0.051282rad/s` 超过 `stopped_velocity_tolerance=0.05rad/s`，随后 JTC 报 `holding position`。已将当前 active controller 的停止速度容差从 0.05 动态调至 0.06rad/s，并加入执行启用时按配置自动设为 0.06；同时把 target slew 从 60mm/s 降到与 Cartesian servo 15mm/s 上限匹配。暂停状态行现会保留 pause reason 和 servo error/qdot 诊断。
- 用户确认当前首要目标是先验证主从运动，不处理桌面避障；因此暂时将 teleop workspace 放宽到 `[-1,-1,-1]` 至 `[1,1,1.5]`，保留关节限位、单步限幅、状态超时和跟踪误差保护。后续正式抓取前再按真实桌面高度恢复工作区约束。
- 现场发现右臂在左臂快速移动约 35mm 后立即因 `right TCP tracking error` 暂停。原因是程序发布目标后同一周期读取的仍是旧实际 TCP，并把暂态追赶误差当成故障。现加入 30 个控制周期宽限、误差持续不下降 15 周期才暂停，并将 tracking error 上限临时放宽到 150mm，用于先验证运动链。
- controller_state 进一步确认 JTC 收到目标，但连续 30Hz 发布的 `0.12/0.30s` 短轨迹被下一周期覆盖，reference 每次只前进约 `0.0003rad`，实际 TCP 几乎不动。将命令窗口调整为 `0.04/0.08s`，匹配 30Hz 更新周期，避免轨迹尚未执行就被重置。
- 上述窗口调整后右臂仍只产生微小脉冲；进一步确认根因是每周期用 measured joints 作为积分起点，反馈延迟会把 command target 重置。现新增 `commanded_joints` 连续命令状态，以上一周期 command target 推进，并仅用 measured joints 做反馈/安全检查。
- 用户反馈连续命令后右臂能动但跟踪慢且抖动。将 Cartesian 平移速度上限从 `15` 提到 `40mm/s`、servo gain 从 `1.5` 提到 `2.0`、关节速度上限提到 `0.12rad/s`，并加入 `0.55` 速度低通；当前仍需空手验证稳定性，未达到正式采集条件前不要录示教。
- 用户继续反馈跟随幅度过小；确认主要瓶颈是 `max_translation_step_m=0.0005` 导致目标最高仅 `15mm/s`。现提高到 `0.002m/cycle`，并将 servo 平移上限提高到 `80mm/s`、gain `2.5`、关节速度上限 `0.20rad/s`、速度滤波系数 `0.75`。仍需空手验证，不直接进入方块示教。

## 2026-09-20 Local ATTACH Teleop 架构第一阶段

### 已实现

- 新增 `src/teleop/` 模块：`leader_reader.py`、`pose_mapper.py`、`teleop_controller.py`、`teleop_safety.py`、`teleop_state_machine.py`、`demo_recorder.py`。
- 新增 `config/teleop_leader_follower.yaml` 和 `scripts/leader_follower_teleop.py`。
- 当前仅开放 XYZ translation-only dry-run；ROS 节点只订阅 `/joint_states`，不创建右臂命令 publisher。相对 mapping 使用配置矩阵/scale；normal 1.0、fine 0.4；右 orientation 固定在 episode 起点。
- 加入 IDLE/ARMED/TELEOP/PAUSED/STOPPED 生命周期、SPACE freeze、R clutch/recenter、F 连续切 fine/normal、workspace block、step limiting、重复安全拒绝自动 pause。
- DemoRecorder 原始 episode 记录同步 wrist RGB 路径/时间戳、right actual/command TCP、joint state、gripper、goal、mode、clutch 和六维 command-to-command action。样本定义为 observation_t 对应 command_t 到 command_t+1 的空间 TCP delta；未配到下一动作的末帧丢弃。

### 验证与限制

- `python3 -m py_compile scripts/leader_follower_teleop.py src/teleop/*.py tests/test_teleop_core.py` 通过。
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /usr/bin/python3 -m pytest -q tests/test_teleop_core.py tests/test_leader_follower_mapping.py tests/test_cartesian_servo.py`：`13 passed`。
- 当前 mapping matrix 是初始 base-frame sagittal Y reflection，需要用户按 XYZ dry-run 分轴核对后才能调整符号。
- 真实 IK/JTC executor 暂未接入；完整6DoF、joint limit/IK连续性保护、抓住方块跟随和ACT正式数据采集均未开放。此阶段 recorder 文件即使带右腕图像也标记为 `dry_run`，不能当成功示教集训练。

### 启动

左臂重力补偿 bringup 已运行后：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh && /usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/leader_follower_teleop.py --dry-run --translation-only
```

操作键和安全边界见 `docs/COMMANDS.md` 3.2.3。

## 2026-09-20 TCP 主从跟随影子程序

### 本次完成

- 新增 `src/controllers/leader_follower_mapping.py`：以左右臂 TCP 起始姿态为锚点，映射左臂空间 TCP 增量到右臂，并支持反射矩阵、TCP delta 和目标包络校验。
- 新增 `scripts/run_tcp_leader_follower.py` 与 `config/leader_follower.yaml`：默认 SHADOW 模式，只读 `/joint_states` 并计算左右臂 FK；真实控制需要配置开关和两个显式 CLI 开关，运行时还要求交互终端。
- 异常时进入 fault lock；暂停后需显式重锚定才可恢复，避免异常后自动重置目标锚点。
- 新增映射/安全包络测试，并在 `docs/COMMANDS.md` 记录影子模式启动命令。

### 验证与限制

- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /usr/bin/python3 -m pytest -q tests/test_leader_follower_mapping.py tests/test_cartesian_servo.py`：`7 passed`。
- `py_compile` 检查通过。
- 尚未连接或控制真机验证主从跟随。当前右臂 Cartesian servo 的既有真机结果不合格，故 `enabled: false` 保持不变；LeRobot 仅用于后续数据集记录，不负责此跟随控制。

### 下一步

先运行文档中的影子模式命令，缓慢移动左臂，核对 `target_delta_mm` 的方向和幅度。影子映射验收后，仍需另行处理右臂伺服精度问题；未解决前不启用真实跟随，也不开始示教数据录制。

### 影子验证现场反馈

- 首次启动打印锚点 `left_tcp=[-0.0276, 0.2041, 0.1004]`、`right_tcp=[-0.0729, -0.1723, 0.1025]`，随后映射输出约 `[-3.1, 4.3, -0.2]mm`。
- 左臂随后大幅移动，计算目标超过 30mm 平移包络，程序按保护停止；此模式没有发布运动命令。
- 调整影子行为：超界仅打印 `SHADOW REJECTED` 并继续运行，不再退出。重启可重设锚点；此次只建议做几毫米的小幅验证。

## 2026-09-20 开通受限跟随执行入口

- 按用户要求开放真实跟随入口：`config/leader_follower.yaml` 的 `enabled` 改为 `true`。
- 保留 CLI 双重显式开关 `--execute --allow-execute`；启动进程仍处待机，只有按 `t` 才切换右臂控制器并开始跟随；再次按 `t` 暂停，`q` 退出。
- 保留 1.5mm/s TCP 平移速度限制、0.025rad/s 关节速度限制、30mm 锚点包络、40mm 实际行程包络、TCP 高度和关节限位保护。
- 在 `docs/COMMANDS.md` 增加真实跟随启动方式和现场急停操作说明。
- 这是执行入口接通，不代表控制器已通过真机精度验收。历史真机 Cartesian servo 测试显示 2mm 指令出现约 2.45mm 误差及串轴，因此首轮必须在无负载、无障碍、急停可及的条件下极小幅试动；程序未由 Codex 自动启动。

### 跟随试运行失败诊断

- 用户实际按 `t` 后日志出现 `FOLLOW ACTIVE`，说明执行参数和按键生效。
- 首个映射目标约为 `[-0.1, -2.6, -0.2]mm`，但下一个关节轨迹被 `right_kin.within_limits()` 拒绝，程序立即暂停并切回右臂 JTC；因此右臂没有可见动作。
- 故障暂停后界面误标成 `SHADOW ONLY`，已修正为 `EXEC PAUSED`；现新增具体关节/当前值/目标值/限位范围诊断，并把按键处理纳入故障保护异常捕获。
- 下一次若再试，先看具体哪个关节限位；若仍触发保护，不得移除 joint-limit guard，应先将右臂摆到不靠近关节限位且高于桌面的操作姿态后再跟随。
- 用户指出软件限位余量过度保守；已将 `joint_limit_margin_rad` 从 `0.04` 降到 `0.005`，不再在真实 URDF 机械关节范围内额外留 0.04 rad 空间。URDF 硬边界仍保留，避免命令机械臂越过物理/驱动安全范围。
- 后续执行日志显示首个可见目标已达 `[-? , -25.9, -?]mm`，随后超过 30mm 锚点平移限值；加上原 `1.5mm/s` Cartesian 速度上限，右臂来不及追上手拖 leader，跟随在明显动作前就被包络中止。
- 按用户“不要微小范围测试”的要求，将跟随 Cartesian 速度上限调整为 `15mm/s`、角速度 `0.12rad/s`、关节速度 `0.08rad/s`；平移包络调整为 `150mm`，实际行程 `180mm`，旋转包络 `0.60rad`。TCP 最低高度和 URDF 关节边界仍保留。
- 用户指出累计工作空间包络不应限制示教；已删除 `max_translation_from_anchor`、`max_rotation_from_anchor` 和 `max_actual_translation_from_anchor` 保护，不再因离开启动锚点一定距离而停止。继续保留 URDF 关节硬范围、0.005rad 数值余量、TCP 最低高度和速度限制。

## 2026-07-27 相机注册

### 当前目标

- 新硬件安装后，先把当前 RealSense 相机写入项目统一配置。
- 后续重新做 chest eye-to-hand、left/right wrist eye-in-hand、夹爪/TCP/grasp offset 标定。

### 当前枚举结果

```text
chest:
  model: Intel RealSense D415
  serial: 035622061159
  usb: 2.1

left_wrist:
  model: Intel RealSense D435
  serial: 216322071123
  usb: 2.1

right_wrist:
  model: Intel RealSense D435
  serial: 236422071100
  usb: 2.1
```

注意：硬件配置已由用户确认：胸部是 D415，两个腕部是 D435。当前配置已按这个事实写入；左右腕 serial 对应关系仍需通过画面人工确认。

### 已更新文件

- 新增统一相机注册表：`config/cameras.yaml`
- 更新 connector 数据采集默认相机：`config/connector_dataset.yaml`
- 更新局部装配相机配置：`config/local_assembly_camera.yaml`

### 当前标定状态

- 三台相机都标记为 `needs_recalibration` / `needs_calibration`。
- 旧的 `config/eye_to_hand_calibration_d415.yaml` 不应继续用于新安装状态。
- USB 当前都枚举为 `2.1`，建议后续检查 USB3 线/口，否则 RGB-D 帧率和深度稳定性可能受影响。

## 2026-07-27

### 今日目标

- 在已有 Stage3/Stage4 基础上做渐进式架构升级。
- 不推翻已有视觉抓取、双臂轨迹、日志、安全控制和 Stage4 air-bimanual 流程。
- 新增可扩展的 Assembly Graph / 增量式装配规划骨架，为后续十字架、多 block 装配和 Local VLA connector insertion 做准备。

### 已完成

- 新增 Assembly Graph 纯逻辑模块：
  - `src/assembly/connector.py`
  - `src/assembly/assembly_graph.py`
  - `src/assembly/assembly_state.py`
  - `src/assembly/__init__.py`
- Assembly Graph 当前支持：
  - block node
  - connector occupancy
  - peg -> hole connection edge
  - `in_assembly` / `assembly_id`
  - 成功插接后的状态更新
  - 查询 free hole、已完成连接、assembly blocks
- 新增 connector template 配置：
  - `config/connector_templates.yaml`
  - 当前定义 `block_20mm` 的 peg、top/bottom/left/right/front/back hole。
- 新增 connector pose 推理模块：
  - `src/perception/connector_pose.py`
  - 支持 `T_world_connector = T_world_block * T_block_connector`
  - 支持输出 connector 位置、轴向、直径、高度/深度字段。
- 新增装配技能纯逻辑模块：
  - `src/skills/parse_task.py`
  - `src/skills/select_next_connector.py`
  - `src/skills/select_support_block.py`
  - `src/skills/update_assembly_state.py`
  - `src/skills/incremental_assembly_planner.py`
- 当前 rule fallback 支持：
  - `"搭建一个十字架"` / `"build a cross"`
  - root block: `B`
  - connection order: `C -> B.top`, `A -> B.left`, `D -> B.right`, `E -> B.bottom`
- 新增 dry-run 脚本：
  - `scripts/plan_incremental_assembly.py`
  - 可输出十字架每一步的 next connector、skill plan 和最终 Assembly Graph。
- 修复/补齐 Stage4 air-bimanual mock/dry-run 路径：
  - `ObserveConnectorsExecutor` 在 mock/dry-run 下返回占位 connector annotation。
  - `AlignConnectorsExecutor` 在 mock/dry-run 下不要求 pixel-TCP mapping 已标定。
  - `GuardedInsertExecutor` 在 mock 下返回占位 guarded insert 成功。
  - 真实执行路径仍保留安全限制。
- 更新 Stage4 dual-arm 测试，使其根据 `config/dual_arm_config.yaml` 的 active strategy 判断 table-stabilized 或 air-bimanual。
- 新增测试：
  - `tests/test_incremental_assembly.py`

### 验证结果

```bash
PYTHONPATH=src PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /usr/bin/python3 -m pytest -q \
  tests/test_incremental_assembly.py tests/test_stage4_demo.py tests/test_stage4_dual_arm.py
```

结果：

```text
11 passed
```

十字架 dry-run：

```bash
PYTHONPATH=src /usr/bin/python3 scripts/plan_incremental_assembly.py \
  --instruction '搭建一个十字架' \
  --simulate-all
```

结果摘要：

```text
increments: 4
order: C, A, D, E
edges: 4
```

Stage4 air-bimanual mock 和 real dry-run 均可跑完现有双 block 连接流程。

### 当前边界

- 新增 `src/skills` 仍是纯规划/状态层，尚未绑定真实 executor。
- `local_connector_insertion` 目前只是 skill boundary，不包含真实 VLA policy。
- `grasp_block_in_assembly`、`orient_source_block`、`move_to_pre_contact` 当前是规划步骤，不会直接控制机械臂。
- support block selection 当前是启发式评分，尚未接入真实可达性、碰撞、夹爪遮挡评估。
- connector pose 已支持模板计算，但还没接入在线 6D pose / FoundationPose 输出到完整执行闭环。

### 下次继续

1. 把 `AssemblyTaskGoal` / `AssemblyState` 接入 Stage4 run logger。
2. 新增 executor adapter：
   - `estimate_connector_pose`
   - `grasp_single_block`
   - `grasp_block_in_assembly`
   - `move_to_pre_contact`
3. 将现有 pointcloud / CAD 6D pose 输出转换成 `BlockNode.pose`。
4. 做两个 block 自动连接闭环前，先完成 connector pose dry-run 可视化。
5. Local VLA 暂不训练；先定义 dataset schema 和 pre-contact 数据采集入口。

## 2026-07-16

### 今日目标

- 继续方案 2：接 FoundationPose / MegaPose 这类 `CAD + RGB-D + mask -> 6D pose` 方法，用于 20 mm block 空中拼接。
- 标定并验证局部 D415 相机，确认 D415 能否用于手持 block 的 6D pose 和后续 TCP 目标计算。

### 已完成

- Docker / FoundationPose 环境已跑通：
  - Docker GPU 可用。
  - FoundationPose 源码位于 `/tmp/FoundationPose`。
  - 镜像为 `wenbowen123/foundationpose:latest`。
  - FoundationPose 运行时使用 `--debug 0`，避免 Qt/debug 可视化崩溃。
- 完成 D415 eye-to-hand 标定一次：
  - D415 serial: `035622061159`
  - 标定数据目录：`raw_data/calibration/eye_to_hand/d415_session_001`
  - 样本数：30
  - 输出：`config/eye_to_hand_calibration_d415.yaml`
  - 求解结果内部残差：
    - mean translation error: `0.0162 m`
    - max translation error: `0.0333 m`
    - mean rotation error: `2.36 deg`
    - max rotation error: `4.47 deg`
- D415 + manual ROI 采集了手持 red block 的 FoundationPose 输入包：
  - `/tmp/openarm_cad_pose_input/20260716_201532_638285`
  - 修正了该包的 D415 intrinsics 来源，避免误用 D435 标定参数。
  - FoundationPose overlay 视觉上能对齐 red block。
- 验证 `T_tcp_peg` 时发现异常：
  - 由 FoundationPose block pose + live-state FK 计算得到的 `T_tcp_peg` 长度约 `0.37 m`。
  - 这与实际夹持 block 尺寸明显不符，因此不能用于抓取/插接执行。
- 增强了 `scripts/validate_eye_to_hand_calibration.py`：
  - 点击画面后立即 flush 输出。
  - 点击位置会在画面上画红圈，并显示 `P_base`。
  - 支持把 live-state + URDF FK 的 `openarm_right_hand` / `openarm_right_hand_tcp` 投影到 D415 图像中，用紫色圈显示。
- 用增强验证窗口做了关键排查：
  - 鼠标点击 red block 得到 `P_base` 约 `[0.02, -0.05, 0.32]`。
  - 当前 live-state + URDF FK 得到：
    - `openarm_right_hand` 约 `[0.297, -0.143, 0.406]`
    - `openarm_right_hand_tcp` 约 `[0.368, -0.106, 0.406]`
  - 二者相差约 `30-36 cm`，不能用于真机执行。
  - 用户手动移动右夹爪后，紫色 hand/tcp 投影会跟着移动，方向也正确。
- 静态检查 `d415_session_001`：
  - 30 条样本内部自洽。
  - base 下末端位置覆盖约 `21 cm / 35 cm / 14 cm`。
  - 相机下标定板位置覆盖约 `36 cm / 15 cm / 23 cm`。
  - 姿态变化最大接近 `90 deg`。
  - 相邻样本没有明显重复，最小相邻位移约 `3.5 cm`。
  - leave-one-out 求解稳定：去掉任意一张，`T_base_camera` 最多变化约 `6 mm / 0.8 deg`。
- 增强了 `scripts/collect_eye_to_hand_data.py`：
  - 后续每个 sample 会记录 live-state 文件路径、live-state 时间戳、7 个原始关节值、夹爪值。
  - 这样可以回查按 `s` 保存瞬间的关节源是否新鲜、是否对应当前姿态。

### 当前判断

- 当前异常基本不是 FoundationPose / CAD 模型不准导致的。
  - 因为红圈/紫圈验证没有使用 FoundationPose，也没有使用 CAD 模型。
  - 该验证只使用 D415 深度点、D415 外参、live-state 关节和 URDF FK。
- `d415_session_001` 内部非常自洽，不像少数坏样本、姿态重复或标定板明显松动导致。
- live-state / URDF FK 大方向是对的：
  - 紫色 hand/tcp 投影会跟随真实右夹爪移动，方向也正确。
- 最可疑的是系统性外参问题：
  - `config/eye_to_hand_calibration_d415.yaml` 的 `T_base_camera` 和真实 D415-to-base 几何关系不一致，或采集时的 frame/姿态源和今天验证时存在系统性差异。

### 不能继续做的事

- 不能用当前 D415 标定结果继续计算 `T_tcp_peg`。
- 不能把当前 FoundationPose block pose 直接转成机械臂执行目标。
- 在 D415 外参验证通过前，不应进行自动插接动作。

### 下次继续

1. 重新采 D415 eye-to-hand 标定数据，输出新目录，例如：
   - `raw_data/calibration/eye_to_hand/d415_session_002`
2. 采集要求：
   - ChArUco 板必须刚性固定在右夹爪 / 右手上。
   - 采集 25-30 张。
   - 覆盖左、右、高、低、近、远，以及不同板面倾角。
   - 每次按 `s` 前确认机械臂稳定、ChArUco detected。
3. 求解新 D415 外参后，先不要跑 FoundationPose 执行链路。
4. 先打开增强验证窗口：
   - 检查紫色 `openarm_right_hand` / `openarm_right_hand_tcp` 投影是否贴近真实右夹爪。
   - 点击 block 或标定板关键点，确认 `P_base` 与 FK 位置在合理误差内。
5. 只有 D415 外参验证通过后，再重新采 red block FoundationPose package，并重新计算 `T_tcp_peg`。

### 相关文件

- D415 标定结果：`config/eye_to_hand_calibration_d415.yaml`
- D415 标定数据：`raw_data/calibration/eye_to_hand/d415_session_001`
- D415 验证脚本：`scripts/validate_eye_to_hand_calibration.py`
- D415 采集脚本：`scripts/collect_eye_to_hand_data.py`
- FoundationPose 输入包：`/tmp/openarm_cad_pose_input/20260716_201532_638285`
- gravity compensation live-state：
  - `/tmp/openarm_right_arm_live_state.yaml`
  - `/tmp/openarm_left_arm_live_state.yaml`

## 2026-07-27 11:59 CST - Chest D415 Recalibration And Table Plane Compensation

### 背景

- 用户重新安装了观察相机系统：
  - 胸部相机：D415，serial `035622061159`
  - 两个腕部相机：D435，serial `236422071100` / `216322071123`
- 旧 D415 eye-to-hand 标定曾出现明显系统偏差，不能继续作为真机执行外参。

### 已完成

- 重新采集胸部 D415 eye-to-hand 数据：
  - 数据目录：`raw_data/calibration/eye_to_hand/chest_d415_session_002`
  - 样本数：15
  - 每条样本包含 live-state 时间戳、7 个右臂关节、gripper 值。
- 修复 `scripts/collect_eye_to_hand_data.py`：
  - live-state YAML 里的 `recorded_at` 可能被解析成 `datetime`，已统一转成 JSON 可写字符串。
- 解算新 D415 外参：
  - 输出：`config/calibration/chest_d415_eye_to_hand.yaml`
  - mean translation error: `0.0154 m`
  - max translation error: `0.0309 m`
  - mean rotation error: `1.62 deg`
  - max rotation error: `3.18 deg`
- 修复 `scripts/validate_eye_to_hand_calibration.py` 的 OpenCV 路径选择：
  - 使用 `/usr/lib/python3/dist-packages/cv2.cpython-310-x86_64-linux-gnu.so`
  - 该版本同时具备 GTK3 GUI 和 ChArUco API。
- 用户用验证窗口确认：
  - 紫色 FK 投影与真实右夹爪位置/方向明显对齐。
  - 新 D415 外参可作为后续胸部视觉定位基础。

### 桌面平面补偿

- 用户点击桌面左右两端发现 `P_base.z` 相差约 `2-3 cm`。
- 用 6 个桌面点击点拟合 workspace plane：
  - 配置：`config/calibration.yaml`
  - normal: `[-0.0067485, 0.0674849, 0.9976975]`
  - offset_d: `-0.2598560`
  - centroid z: `0.2581939 m`
  - RMS error: `0.00118 m`
- 更新 `config/calibration.yaml`：
  - `eye_to_hand.calibration_file` 指向 `config/calibration/chest_d415_eye_to_hand.yaml`
- 更新平面求交逻辑：
  - `config/planar_calibration.py`
  - `src/perception/planar_calibration.py`
  - 像素到世界坐标现在使用相机射线与 workspace plane 求交，而不是固定 `workspace_plane_z_m`。
- 更新 `scripts/run_visual_move_to_block.py`：
  - 真实移动前根据检测到的 block `x/y` 查询局部桌面高度 `workspace_z_at(x, y)`。
  - 后续视觉 hover z 会随桌面倾斜变化。

### 验证

- 静态检查：
  - `/usr/bin/python3 -m py_compile config/planar_calibration.py src/perception/planar_calibration.py scripts/run_visual_move_to_block.py scripts/fit_workspace_plane.py`
- 单元测试：
  - `PYTHONPATH=src PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /usr/bin/python3 -m pytest -q tests/test_stage3_config.py tests/test_stage4_demo.py tests/test_stage4_dual_arm.py tests/test_incremental_assembly.py`
  - 结果：`15 passed`

### 当前判断

- 新 D415 eye-to-hand 标定可以进入下一步视觉定位/抓取验证。
- 不能再使用单一固定桌面高度；20mm block 抓取必须使用 workspace plane 补偿。
- 下一步应做静态 block 定位验证，然后再进入单 block 视觉抓取 dry-run / guarded execution。

## 2026-07-27 13:40 CST - OpenArm Hardware Gravity Feedforward

### 背景

- 真机 JTC 执行视觉 hover / 小轨迹时，动作开始前用户观察到右臂会向下掉一下。
- 仅靠上层 `safe_controller_hold.py` 保持当前关节可以消除控制器切换风险，但无法从根本上改善底层抗重力能力。
- 决定在 `openarm_hardware` 底层加入基于 URDF/KDL 的 gravity feedforward，而不是继续依赖外部 gravity compensation 示教程序。

### 已完成

- 修改 `/home/yjd/openarm_ws/src/openarm_ros2/openarm_hardware`：
  - 在 `OpenArm_v10HW::write()` 中将 `tau_commands_ + gravity_torque` 发送给 MIT 参数接口。
  - 使用 `openarm_teleop/src/controller/dynamics.cpp` 的 KDL 动力学计算 7 轴 gravity torque。
  - 增加参数：
    - `gravity_compensation_enabled`
    - `gravity_compensation_scale`
    - `gravity_compensation_ramp_seconds`
    - `gravity_compensation_urdf_path`
  - 默认比例 `0.75`，2 秒渐入，单周期 torque slew limit `0.04`，并限制最大前馈力矩。
- 修改 `/home/yjd/openarm_ws/src/openarm_description` xacro：
  - 将 gravity feedforward 参数透传到左右臂 hardware plugin。
  - 默认 URDF 路径固定为 `/home/yjd/openarm_ws/generated/v10_bimanual.urdf`，不再依赖 `/tmp`。
- 重新生成：
  - `/home/yjd/openarm_ws/generated/v10_bimanual.urdf`
- 重新编译：
  - `openarm_description`
  - `openarm_hardware`

### 新版真机 bringup

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
bash /home/yjd/openarm_ws/scripts/configure_canfd.sh
ros2 launch openarm_bringup openarm.bimanual.launch.py \
  arm_type:=v10 \
  hardware_type:=real \
  left_can_interface:=can1 \
  right_can_interface:=can0 \
  left_hand:=true \
  right_hand:=true \
  return_to_zero_on_activate:=false \
  gravity_compensation_enabled:=true \
  gravity_compensation_scale:=0.75 \
  gravity_compensation_ramp_seconds:=2.0 \
  gravity_compensation_urdf_path:=/home/yjd/openarm_ws/generated/v10_bimanual.urdf
```

### 验证结果

- bringup 日志确认：
  - `Gravity feedforward enabled for left arm: scale=0.75 ramp=2.00s leaf=openarm_left_hand`
  - `Gravity feedforward enabled for right arm: scale=0.75 ramp=2.00s leaf=openarm_right_hand`
- controller 状态：
  - `joint_state_broadcaster active`
  - `left_joint_trajectory_controller active`
  - `right_joint_trajectory_controller active`
  - 左右 gripper controller active
- 右臂静态保持 8 秒：
  - max joint drift: `0.000 deg`
- 右臂 TCP 向上 `2cm` 小幅 Cartesian 测试：
  - 路径 fraction: `1.000`
  - FollowJointTrajectory success
  - target TCP: `(-0.0739, -0.2127, 0.1257)`
  - actual TCP: `(-0.0774, -0.2182, 0.1252)`
  - position error: `0.0065 m`
- 上抬后继续保持 8 秒：
  - max joint drift: `0.000 deg`
  - TCP drift: 约 `0.3 mm`

### 当前判断

- 底层 gravity feedforward 已经真正进入当前 bringup，不再只是上层脚本保持。
- 当前姿态下未复现明显下坠；JTC 静态误差仍有约 `1-2 deg` 量级，但没有继续漂移。
- 下一步可继续做小幅视觉 hover / guarded movement；如果用户仍肉眼看到动作起步瞬间下沉，再继续调 `gravity_compensation_scale` 或 JTC PID。

## 2026-07-27 13:52 CST - Right Wrist D435 Eye-In-Hand Calibration Session 001

### 背景

- 为 Local VLA connector insertion 和腕部近距离视觉反馈，需要标定右腕 D435 相对右臂 TCP 的固定外参。
- 采集时不能同时启动 ROS bringup；右臂使用外部 gravity compensation，采集脚本读取 `/tmp/openarm_right_arm_live_state.yaml` 中的实时关节状态。

### 已完成

- 新增 eye-in-hand 求解器：
  - `src/calibration/eye_in_hand_calibrator.py`
  - `scripts/solve_eye_in_hand_calibration.py`
- 扩展采集脚本：
  - `scripts/collect_eye_to_hand_data.py`
  - 新增 `--calibration-type eye_in_hand`
- 右腕 D435 采集：
  - camera: `right_wrist_d435`
  - serial: `236422071100`
  - base frame: `openarm_body_link0`
  - ee frame: `openarm_right_hand_tcp`
  - session: `raw_data/calibration/eye_in_hand/right_wrist_d435_session_001`
  - samples: `20`
- 求解输出：
  - `config/calibration/right_wrist_d435_eye_in_hand.yaml`

### 质量结果

```text
num_samples_used: 20
mean_translation_error_m: 0.02093
mean_rotation_error_deg: 1.66
max_translation_error_m: 0.04049
max_rotation_error_deg: 2.61
T_ee_camera_translation: [0.0776, -0.0303, -0.0825]
```

逐样本残差显示最差样本：

```text
sample 09: 40.5 mm
sample 08: 35.0 mm
sample 11: 34.0 mm
sample 04: 27.8 mm
```

剔除最差样本可降低平均误差，但 `T_ee_camera` 的 z 分量变化明显，说明当前数据对解还不够稳定，不能简单靠删样本作为最终外参。

### 当前判断

- 当前右腕外参状态：`calibrated_preliminary`。
- 可以用于粗略投影/验证右腕相机和 TCP 关系。
- 不能用于最终毫米级 connector insertion。
- 下一次重采应提高姿态覆盖：
  - 标定板固定；
  - 相机距离覆盖近/中/远；
  - 增加 roll/pitch/yaw 变化；
  - 避免只平移或只在一个方向看板；
  - 每次保存前机械臂完全静止。

## 2026-07-27 15:20 CST - Right Wrist D435 Eye-In-Hand Calibration Session 005

### 背景

- 之前右腕验证中出现 `target err` 约 `112mm` 的失败结果。
- 后续确认采集和验证必须使用同一个姿态源；本次使用底层 ROS bringup，采集参数加入 `--disable-live-state`，强制从 ROS TF / `/joint_states` 获取 `openarm_body_link0 -> openarm_right_hand_tcp`。
- 右腕 D435 serial: `236422071100`。

### 已完成

- 采集 session:
  - `raw_data/calibration/eye_in_hand/right_wrist_d435_session_005_ros`
  - samples: `40`
- 保存两个筛选候选：
  - `config/calibration/right_wrist_d435_eye_in_hand_session_005_ros_filtered20.yaml`
  - `config/calibration/right_wrist_d435_eye_in_hand_session_005_ros_filtered16.yaml`
- 当前默认文件已切换为 filtered20：
  - `config/calibration/right_wrist_d435_eye_in_hand.yaml`
- 修正 `scripts/collect_eye_to_hand_data.py` 的记录逻辑：
  - 使用 `--disable-live-state` 时不再把样本误标为 `gravity_comp_live_state`。
- 修正 `scripts/validate_eye_in_hand_calibration.py`：
  - 支持 `--pose-source tf`，验证时可直接读取 ROS TF。

### 质量结果

全量 40 张不直接采用：

```text
mean_translation_error: 28.5 mm
max_translation_error: 98.6 mm
```

当前 active filtered20：

```text
num_samples_used: 20
mean_translation_error: 13.7 mm
max_translation_error: 23.4 mm
mean_rotation_error: 2.96 deg
T_ee_camera_translation: [0.0877, -0.0364, -0.0833]
```

filtered16 离线残差更低：

```text
num_samples_used: 16
mean_translation_error: 10.6 mm
max_translation_error: 16.5 mm
mean_rotation_error: 3.00 deg
T_ee_camera_translation: [0.0886, -0.0395, -0.0768]
```

### 现场验证

- filtered20 和 filtered16 都存在姿态相关误差：
  - 多数姿态约 `20mm`；
  - 部分姿态可到 `30-40mm`。
- 用户观察 filtered20 比 filtered16 略好，因此默认采用 filtered20。

### 当前判断

- 右腕 D435 标定状态：`calibrated_candidate_near_field`。
- 可用于：
  - 右腕近距离画面观察；
  - Local VLA connector insertion 的图像输入；
  - 近距离视觉辅助。
- 暂不用于：
  - 全局 block 3D 定位；
  - 单独依赖右腕外参的毫米级 connector pose。
- 全局 block pose 仍以胸部 D415 为主；右腕相机用于 connector 区域近距离反馈。

## 2026-07-27 15:45 CST - L Subassembly Planning Thread Correction

### 背景

- 当前论文主线不是单次 block 移动，也不是停留在两个 block 空中拼接。
- 当前阶段目标是增量式子装配体操作：
  1. 先完成 `C.bottom_hole -> B.peg`，得到 `C-B`；
  2. 再选择 `B` 作为 support block；
  3. 左臂通过 `grasp_block_in_assembly(B)` 抓住已有子装配体；
  4. 右臂抓取新 block `D`，执行 `D.peg -> B.right_hole`；
  5. 得到 L 子装配体 `C-B-D`。

### 已完成

- 扩展 `src/skills/parse_task.py`：
  - 支持 `L子装配体` / `子装配体L` / `L-shape` 任务解析。
  - 输出目标：
    - `C.bottom_hole -> B.peg`
    - `D.peg -> B.right_hole`
- 新增 dry-run 入口：
  - `scripts/plan_l_subassembly.py`
- 新增 support grasp 纯规划模块：
  - `src/skills/grasp_block_in_assembly.py`
  - 当前只输出推荐接近面/避让面，不直接生成真机 TCP 姿态。
- 扩展测试：
  - `tests/test_incremental_assembly.py`
  - 验证第二步必须选择 `B` 作为 support block；
  - 验证第二步 skill plan 包含 `grasp_block_in_assembly`，并避开 `right_hole`。
  - 验证 `D -> B.right_hole` 时推荐从 `left_hole` 方向接近 support block。

### 验证结果

```text
PYTHONPATH=src PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /usr/bin/python3 -m pytest -q tests/test_incremental_assembly.py
8 passed
```

手动检查 `完整的子装配体L`：

```text
step1: C.bottom_hole -> B.peg, support=B as anchor
step2: D.peg -> B.right_hole, support=B, score=6.5
step2 skills:
detect_block
estimate_connector_pose
grasp_block_in_assembly
grasp_single_block
orient_source_block
move_to_pre_contact
local_connector_insertion
verify_connection
update_assembly_state
```

### 下一步

- 不直接训练 VLA。
- 下一步实现和验证 `grasp_block_in_assembly(B)` 的真机前置能力：
  - 输入 Assembly Graph 中 `C-B` 的已连接状态；
  - 根据下一目标 connector `B.right_hole` 选择避让抓取面；
  - 生成左臂抓取 B 的目标姿态；
  - 先 dry-run / RViz 检查，再真机小步验证。

## 2026-07-27 16:05 CST - Physical Connector Model and Grasp Face Selection

### 背景

- 用户明确当前 block 物理结构是：一个顶部 peg、五个 hole。
- 因此旧示例中的 `B.top_hole` 不符合真实物理结构。
- 第一块上方连接应表示为 peg/hole 成对连接：
  - `C.bottom_hole -> B.peg`

### 已完成

- 修正 connector model：
  - `config/connector_templates.yaml` 删除不存在的 `top_hole`；
  - `src/assembly/assembly_graph.py` 允许 peg/hole 任意方向成对连接，不再强制 `source=peg,target=hole`。
- 更新任务解析：
  - L 子装配体：
    - `C.bottom_hole -> B.peg`
    - `D.peg -> B.right_hole`
  - 十字架：
    - `C.bottom_hole -> B.peg`
    - `A.peg -> B.left_hole`
    - `D.peg -> B.right_hole`
    - `E.peg -> B.bottom_hole`
- 新增初始 block 抓取面选择：
  - `src/skills/grasp_face_selector.py`
  - `scripts/plan_initial_block_grasp_faces.py`

### 当前抓取面规则

- B 作为第一步 target：避开 `B.peg`。
- C 作为第一步 source：避开 `C.bottom_hole`。
- 候选抓取面优先侧面，底面惩罚，peg 不作为抓取面。
- 输出 `T_world_grasp` 作为后续 IK/MoveIt 输入，但尚未绑定真实夹爪 TCP 偏置。

### 验证结果

```text
PYTHONPATH=src PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /usr/bin/python3 -m pytest -q tests/test_incremental_assembly.py
10 passed
```

## 2026-07-27 16:20 CST - Startup Pose Changed from Ready to Clearance High

### 背景

- 机械臂 bringup 后默认双臂下垂。
- 原先从下垂直接规划到 `ready` 容易扫过桌面，存在碰撞风险。
- 用户确认不再需要 `ready_pose` 作为入口姿态，启动后直接进入 clearance high。

### 已完成

- 单臂默认 startup target 改为：
  - `clearance_high`
- 双臂默认 startup target 改为：
  - right arm: `clearance_high`
  - left arm: `left_clearance_high`
- 默认恢复策略改为：
  - `moveit_ready_strategy: via_side`
  - 先走侧向/抬高手臂分段路径，再到 clearance high。
- `DualArmManager` 现在会按 arm 自动设置 `moveit_ready_side`：
  - right -> right
  - left -> left
- `--go_to_ready` CLI 名字暂时保留兼容旧命令，但实际目标读取配置中的 startup clearance pose。

### 修改文件

- `config/robot_config.yaml`
- `config/dual_arm_config.yaml`
- `src/robot/openarm_client.py`
- `src/robot/dual_arm_manager.py`
- `src/main.py`
- `scripts/moveit_ready_via_side.py`

### 验证结果

```text
PYTHONPATH=src PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /usr/bin/python3 -m pytest -q \
  tests/test_stage3_config.py tests/test_stage4_dual_arm.py tests/test_incremental_assembly.py
17 passed
```

历史 `ready` teaching point 暂时保留在 `config/teaching_points.yaml` 中，用于回溯旧日志；后续默认真机入口不再使用它。

## 2026-07-27 16:35 CST - FoundationPose Restored to Stable Path and Grasp Face Dry-Run Connected

### 背景

- 原 FoundationPose 源码和 CAD pose 输入包放在 `/tmp`，重启后丢失。
- Docker image `wenbowen123/foundationpose:latest` 仍在本机，不需要重新下载大镜像。
- 用户之前下载的 FoundationPose 权重 zip 仍在 `~/下载`。

### 已完成

- 将 FoundationPose 源码固定恢复到：
  - `/home/yjd/openarm_external/FoundationPose`
- 将权重解压到：
  - `/home/yjd/openarm_external/FoundationPose/weights/2023-10-28-18-33-37`
  - `/home/yjd/openarm_external/FoundationPose/weights/2024-01-11-20-02-45`
- 用 Docker 编译 `mycpp` 扩展，解决：
  - `AttributeError: module 'mycpp' has no attribute 'cluster_poses'`
- CAD pose 输入包改为保存到稳定项目目录：
  - `/home/yjd/openarm_skill_graph_demo/results/cad_pose_input`
- 使用胸部 D415 重新采集一张 red block package：
  - `results/cad_pose_input/20260727_162926_945228/package.json`
- FoundationPose 已成功输出：
  - `foundationpose_scene/debug/ob_in_cam/000000.txt`
- 导入为项目统一 pose：
  - `foundationpose_result_standardized.json`
- 渲染 overlay：
  - `foundationpose_overlay.png`
- 新增从 CAD pose 结果规划抓取面的 dry-run 脚本：
  - `scripts/plan_grasp_faces_from_cad_pose.py`

### 当前结果

- FoundationPose 估计的 block base 坐标中心约为：
  - `[0.367, -0.090, 0.280] m`
- 对第一步 `C.bottom_hole -> B.peg`：
  - 右臂 source block C：避开 `bottom_hole`，最佳抓取面为 `right_hole`。
  - 左臂 target block B：避开 `peg`，最佳抓取面为 `left_hole`。
- 这一步仍是 dry-run，只输出 `T_world_grasp`，还没有绑定夹爪 TCP 偏置和 IK 执行。

### 验证结果

```text
PYTHONPATH=src PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /usr/bin/python3 -m pytest -q tests/test_incremental_assembly.py
10 passed

/usr/bin/python3 -m py_compile scripts/plan_grasp_faces_from_cad_pose.py scripts/estimate_block_pointcloud.py scripts/estimate_block_pose6d.py scripts/prepare_cad_pose_input.py
passed
```

## 2026-07-29 15:30 CST - Right Wrist Local Servo Blocked By TCP Delta Tracking

### 背景

- 右腕 D435 已能在 `right_wrist_block_view_pose` 附近看到 block。
- 已在线采集一次 pixel-to-TCP mapping，数学拟合 `valid: true`，但样本运动噪声较大。
- 用户反馈 1-2mm 视觉伺服小步在画面中几乎看不出运动。

### 诊断

- 新增 `scripts/move_tcp_cartesian_delta.py`：
  - 通过 `/compute_cartesian_path` 生成 TCP base-frame 小位移。
- 新增 `scripts/diagnose_tcp_cartesian_delta_tracking.py`：
  - 固定当前姿态，执行 `+x/-x/+y/-y` 各 10mm。
  - 记录命令位移、实际 TF 位移、误差。
- 诊断日志：
  - `logs/tcp_delta_tracking_latest.json`

### 结果

```text
plus_x  cmd=[+10, 0, 0]mm   actual=[+3.16, -1.14, -3.70]mm   err=7.86mm
minus_x cmd=[-10, 0, 0]mm   actual=[-13.85, -0.08, -6.56]mm  err=7.61mm
plus_y  cmd=[0, +10, 0]mm   actual=[-1.02, +1.26, -5.99]mm   err=10.64mm
minus_y cmd=[0, -10, 0]mm   actual=[-7.09, -10.70, -9.17]mm err=11.61mm
```

### 结论

- 当前 `MoveIt/IK -> joint_trajectory_controller` 链路不适合毫米级 wrist visual servo。
- 局部视觉伺服真实执行已在 `config/local_alignment.yaml` 中标记为 disabled。
- 后续要继续 Local VLA / connector-level insertion，必须先换更合适的底层控制接口：
  - MoveIt Servo；
  - Cartesian velocity servo；
  - 或直接关节/末端增量闭环控制并验证 10mm/5mm/2mm tracking。

## 2026-07-29 15:50 CST - Bottom-Layer Streaming Control Real-Robot Test

### 已检查

- 双臂 bringup 已配置左右 `forward_velocity_controller`，硬件也导出了 velocity interface。
- 但硬件 `write()` 始终同时使用高增益位置目标和速度目标；直接切换 velocity controller
  不能构成独立 Cartesian velocity servo。
- MoveIt Servo 软件包当前未安装。
- bringup 内置重力前馈已启用，默认 scale 为 `0.75`。
- 当前动力学 URDF 只包含旧的 `openarm_right_hand` 质量，没有新夹爪、右腕 D435 和新支架的
  实际 payload/质心模型。

### 新增诊断

- 新增 `scripts/stream_cartesian_delta_forward_position.py`：
  - MoveIt 计算小范围 Cartesian path；
  - 可测试 `forward-position` 和 `jtc-topic` 两种实验后端；
  - 包含关节速度、位移、TCP 高度和补偿量上限；
  - 仅用于诊断，不允许用于 connector insertion。

### 真机结果

```text
JTC action +Z 10mm:
  TCP error 7.9-11.6mm

forward-position +Z 5mm + feedback:
  执行结束时 TCP error 1.73mm
  切回 JTC 后又发生约 3mm 回弹

JTC topic 20Hz hold:
  发布期间 TCP error 0.69mm
  单次保持可进入 1mm 量级

JTC topic +X 3mm:
  发布期间 TCP error 3.39mm
  停止后约 2.87mm

JTC topic segmented settle hold:
  发布结束时 TCP error 1.65mm
  停止后稳定误差约 4.0mm
```

日志：

- `logs/forward_position_tcp_delta_feedback_latest.json`
- `logs/jtc_stream_hold_20hz_latest.json`
- `logs/jtc_stream_plus_x_3mm_latest.json`
- `logs/jtc_stream_hold_settled_latest.json`

### 结论

- 控制器已恢复为 `right_joint_trajectory_controller active`，
  `right_forward_position_controller inactive`。
- 上层关节补偿能显著减小瞬时误差，但退出后的平衡点不稳定，不能作为 Local VLA 底层。
- `config/local_alignment.yaml` 继续保持 `alignment.enabled: false`。
- 下一步应先在 OpenArm 硬件层完成新末端 payload/质心建模、重力前馈验证和可配置 hold gains，
  再重新验收 `10mm -> 5mm -> 2mm` 三档 TCP tracking。

## 2026-07-29 15:56 CST - Estimated Bimanual Wrist Payload Installed

### 背景

- 左右臂都使用新夹爪、腕部 D435、打印支架和随动线缆。
- KDL 重力链的 leaf 为 `openarm_{left,right}_hand`，两个 finger 分支质量不会进入该链。
- 右腕 eye-in-hand 外参提供了 D435 相对 hand 的大致安装方向；左腕尚无最终外参，因此按左右镜像处理。

### 初始估算

每侧聚合：

```text
hand body                 0.350kg
two finger branches       0.072kg
D435 + mount + cable      0.150kg
aggregate mass            0.57205091kg
```

聚合质心，单位 m，坐标系为各自 `openarm_*_hand`：

```text
left:  [0.02380637,  0.00831107, 0.02215314]
right: [0.02380637, -0.00831107, 0.02215314]
```

### 修改

- 新增：
  - `/home/yjd/openarm_ws/src/openarm_description/config/hand/openarm_hand/left_inertials_estimated.yaml`
  - `/home/yjd/openarm_ws/src/openarm_description/config/hand/openarm_hand/right_inertials_estimated.yaml`
- 修改：
  - `/home/yjd/openarm_ws/src/openarm_description/urdf/robot/openarm_robot.xacro`
- 重建：
  - `colcon build --packages-select openarm_description --symlink-install`
- 新生成并通过 `check_urdf`：
  - `/home/yjd/openarm_ws/generated/v10_bimanual.urdf`
- 原模型备份：
  - `/home/yjd/openarm_ws/generated/v10_bimanual.before_payload_estimate_20260729.urdf`

### 状态

- 当前正在运行的 bringup 仍使用启动时载入的旧动力学模型。
- 新估算只在下次停止并重新启动 bringup 后生效。
- `alignment.enabled` 继续保持 `false`；必须先检查重启后的双臂静态保持，再重新执行 TCP tracking 验收。

## 2026-07-29 16:02 CST - Estimated Payload First Real-Robot Validation

### 启动确认

- 左右 hardware 均成功加载：
  - aggregate hand mass `0.57205091kg`
  - gravity feedforward scale `0.75`
  - KDL leaf `openarm_left_hand` / `openarm_right_hand`
- launch 日志没有 gravity dynamics 初始化失败。

### 静态保持

```text
left  7.9s max joint drift: 0.022deg
right 7.9s max joint drift: 0.000deg
right TCP drift:            0.000mm
```

### TCP 微动

```text
command +Z 5mm:
  actual delta approximately [+1.07, +1.08, +3.66]mm
  3D TCP error approximately 2.03mm

command +Z 10mm:
  final TCP error 3.3mm
  Z motion approximately 8mm with approximately 2.6mm Y cross-axis error
```

两次 action 均因 goal tolerance 超时。终点关节位置误差已经很小，最大约
`0.00153rad / 0.087deg`；主要超时原因是近零速度反馈量化可达到
`0.0366rad/s`，高于原 `stopped_velocity_tolerance=0.03rad/s`。

### 调整

- 将左右 JTC 的 `stopped_velocity_tolerance` 从 `0.03` 调整为 `0.05rad/s`。
- 重建 `openarm_bringup` 成功。
- 下一轮保持相同 payload/CoM，只把 gravity feedforward scale 从 `0.75` 提高到 `0.90`，
  重新验证静态保持和 `10mm -> 5mm -> 2mm` tracking。
- Local alignment 继续保持 disabled。

## 2026-07-29 16:18 CST - Gravity Scale 0.90 Real-Robot Validation

### Launch 参数修复

- 修复 `/home/yjd/openarm_ws/src/openarm_ros2/openarm_bringup/launch/openarm.bimanual.launch.py`：
  - 声明并传递 `gravity_compensation_enabled`；
  - 声明并传递 `gravity_compensation_scale`；
  - 声明并传递 `gravity_compensation_ramp_seconds`；
  - 声明并传递 `gravity_compensation_urdf_path`。
- 修复前，命令行即使传入 `gravity_compensation_scale:=0.90`，xacro 仍使用默认值 `0.75`。
- 安装后生成检查确认左右臂均得到 `gravity_compensation_scale=0.90`。
- 真机启动日志确认左右硬件接口均为：

```text
gravity_compensation=enabled
gravity_scale=0.90
leaf=openarm_{left,right}_hand
```

### 静态保持

```text
left  7.9s max joint drift: 0.022deg
right 7.9s max joint drift: 0.000deg
right TCP drift:            0.000mm
```

静止控制器采样 458 帧：

```text
max reported joint velocity: 0.036630rad/s
max joint position error:    0.000381rad
```

### 右臂 TCP 向上微动

所有运动均为当前位置沿 base frame `+Z`，每次先完成 100% Cartesian
plan-only 检查，再执行：

```text
command +Z 10mm:
  final 3D TCP error: 2.7mm
  FollowJointTrajectory: success

command +Z 5mm:
  final 3D TCP error: 2.1mm
  FollowJointTrajectory: goal-time-tolerance timeout

command +Z 2mm:
  measured delta approximately [-1.1, -0.4, +0.6]mm
  final 3D TCP error: 1.9mm
  FollowJointTrajectory: goal-time-tolerance timeout
```

### 结论

- 新 payload 模型配合 `gravity_scale=0.90` 已通过双臂静态保持验证，未出现持续下沉或振荡。
- `10mm` TCP 指令比 `0.75` 比例时略有改善，但 `5mm/2mm` 指令仍受关节分辨率、
  摩擦、反馈量化和位置控制死区影响。
- 当前底层只能视为毫米级粗定位，不能直接承担 connector 最后亚毫米插接。
- `alignment.enabled` 必须继续保持 `false`。
- 后续 Local VLA/visual servo 应采用独立的低速 Cartesian servo/阻抗或速度控制层，
  并保留 JTC 用于 pre-contact 之前的确定性大范围运动。

## 2026-07-29 16:36 CST - Dedicated Cartesian Servo Prototype and Rejection

### 实现

- 新增纯几何控制模块：
  - `src/controllers/serial_chain_kinematics.py`
  - `src/controllers/cartesian_servo.py`
- 新增安全真机入口：
  - `scripts/run_cartesian_servo_delta.py`
- 新增独立配置：
  - `config/cartesian_servo.yaml`
- 新增左右 `position + velocity` JointTrajectoryController：
  - `left_cartesian_servo_controller`
  - `right_cartesian_servo_controller`
- 修改 OpenArm hardware controller switch：
  - 切换时用实测关节位置建立 hold；
  - 清除停止接口遗留的 velocity/effort command；
  - 防止切回普通 JTC 后继续施加旧速度。

servo 具备以下约束：

```text
max translation:        10mm
max linear speed:       4mm/s
max joint speed:        0.05rad/s
command watchdog stop:  0.30s
minimum TCP z:          50mm
joint-limit margin:     0.02rad
explicit execute gate:  required
```

### 离线和 fake hardware

- Python 几何与控制器配置测试：`2 passed`。
- `openarm_hardware` 和 `openarm_bringup` 编译成功。
- 独立 `ROS_DOMAIN_ID=99` fake hardware 完整验证通过：
  - 自动加载 inactive servo controller；
  - 从普通 JTC 严格切换到 servo；
  - 右臂执行 `+Z 2mm`；
  - 最终误差 `0.394mm`；
  - 连续 4 个稳定周期后停车；
  - 严格切回普通 JTC，servo 恢复 inactive。

### 真机结果

第一次使用普通 position + velocity 前瞻：

```text
command:             +Z 2.0mm
actual response:     approximately zero
final target error:  1.985mm
```

加入有界 `0.006rad` breakaway position lead 后：

```text
command:             +Z 2.0mm
actual TCP delta:    [-1.728, -0.428, +0.322]mm
final target error:  2.447mm
```

breakaway 克服了部分静摩擦，但不同关节的真实响应不一致，导致模型雅可比计算出的
联合动作在真机上退化为横向运动。继续增大统一 gain/lead 会放大该问题，因此拒绝此方案。

### 最终状态

- `config/cartesian_servo.yaml -> enabled: false`
- `config/local_alignment.yaml -> alignment.enabled: false`
- `right_cartesian_servo_controller: inactive`
- 左右普通 JTC、夹爪控制器和 joint state broadcaster 均为 active。
- 停止测试后右臂 5 秒关节/TCP 漂移均为 `0`。
- 下一步必须先辨识每关节的 direction-dependent breakaway/response，
  或实现带安全力矩限制和接触反馈的 Cartesian impedance controller；
  不能把当前模型 servo 接入 Local VLA。

## 2026-07-29 16:52 CST - Real Joint Breakaway Identification

### 实现与安全边界

- 新增 `scripts/identify_joint_breakaway.py`，通过独立 inactive servo JTC
  执行有界单关节短脉冲。
- 每次测试均记录关节实测位移、交叉关节响应、TCP 位移、控制器输出和返回残差。
- 脚本结束或异常时先发送实测位置 hold，再严格切回普通 JTC。
- 真机测试期间约束：
  - TCP 最低高度：`50mm`
  - TCP 最大测试位移：`15mm`
  - 单关节总测试包络：`0.03rad`
- fake hardware 先完成 8 次测试，关节响应、返回和控制器切换均正确。

### 右臂真机结果

基础测试覆盖关节 `1/4/6/7`、双向 `0.002/0.004/0.006rad`；补充测试将
关节 4 双向扩展到 `0.010rad`，将关节 6 正向扩展到 `0.010rad`。

```text
joint 1 positive: breakaway command 0.006rad -> measured +0.000381rad
joint 1 negative: breakaway command 0.006rad -> measured -0.000381rad
joint 4 positive: no response through 0.010rad
joint 4 negative: no response through 0.010rad
joint 6 positive: breakaway command 0.008rad -> measured +0.000381rad
joint 6 negative: command 0.006rad -> discontinuous -0.003433rad jump
joint 7 positive: breakaway command 0.006rad -> measured +0.000381rad
joint 7 negative: breakaway command 0.006rad -> measured -0.000381rad
```

原始数据：

- `logs/joint_breakaway_right_latest.json`
- `logs/joint_breakaway_right_joint4_extended.json`
- `logs/joint_breakaway_right_joint6_positive_extended.json`

### 分析结论

- 新增 `scripts/analyze_joint_breakaway.py` 和
  `src/controllers/joint_response_identification.py`。
- 生成 `config/joint_response_compensation.yaml`，明确保持 `enabled: false`。
- 关节响应同时存在未响应、编码器量化小响应和方向相关突跳，不能用常数 gain
  或统一 position lead 建立可靠的 Cartesian servo。
- `config/cartesian_servo.yaml` 和 `config/local_alignment.yaml` 继续禁用执行。
- 下一底层路线应采用可限制接触力的 Cartesian impedance/effort controller，
  或先修正驱动器侧位置接口的死区与分辨率；当前补偿表不能提供给 Local VLA。

测试后状态：

```text
right_joint_trajectory_controller: active
right_cartesian_servo_controller:  inactive
right arm 5s max joint drift:      0.022deg
controller position error:         0.000deg
```

离线测试：

```text
tests/test_cartesian_servo.py
tests/test_joint_response_identification.py
4 passed
```

## 2026-07-29 17:08 CST - Watchdog Cartesian Impedance Controller

### 底层实现

新增 ROS2 controller 插件：

```text
/home/yjd/openarm_ws/src/openarm_ros2/openarm_cartesian_impedance_controller
```

控制结构：

```text
joint_trajectory_controller -> position hold
cartesian_impedance_controller -> effort overlay
tau = J^T (K * pose_error - D * tcp_velocity)
```

两个控制器占用不同 command interface，可同时 active。阻抗控制器包括：

- 控制循环内部 `150ms` target watchdog；
- Cartesian stiffness/damping；
- wrench、逐关节 effort 和 effort slew-rate 限幅；
- 激活姿态相对目标平移/旋转限制；
- 实际 TCP 平移/旋转包络；
- TCP 最低高度；
- 从 URDF 读取的七关节上下限和 `0.02rad` margin；
- 无目标、超时、越界或 deactivate 时 effort 回零；
- 20Hz 实时诊断输出。

项目侧新增：

- `config/cartesian_impedance.yaml`，保持 `enabled: false`；
- `scripts/run_cartesian_impedance_delta.py`；
- 执行双重门 `--execute --allow-execute`；
- 仿真绕过禁用只允许非默认 `ROS_DOMAIN_ID`；
- 脚本结束前验证 watchdog 已将 effort 降为零并退回 inactive。

### 编译与假硬件

以下包编译成功：

```text
openarm_cartesian_impedance_controller
openarm_bringup
```

独立 `ROS_DOMAIN_ID=99` fake hardware 结果：

```text
right JTC:                         active throughout
right impedance controller:       active only during test, then inactive
command:                           base +X 1mm
maximum reported effort:           0.113522Nm
final reported effort:             0.000000Nm
watchdog cleared:                  true
```

安全拒绝验证：

```text
fake zero pose joint4 at URDF lower limit:
  activation target execution rejected by joint margin

fresh +X 4mm target:
  command_fresh=1
  safety_ok=0
  all effort commands=0
```

左右控制器均可完成 KDL、URDF 限位和参数配置并保持 inactive。

### 真机前置检查

当前真机只读结果：

```text
right TCP:                         [-0.076272, -0.192377, 0.106129]m
all joint lower/upper margins:     >0.02rad
right effort interfaces:           available, unclaimed
right JTC:                         active
right arm 3s max drift:            0.022deg
```

当前真机 controller_manager 启动早于新插件安装，其进程环境和参数中没有新
controller package/type，因此不能在本次 bringup 中正常动态加载。下一步需要：

1. 机械臂获得可靠机械支撑，避免 controller_manager 重启期间电机 disable 导致下落。
2. 受控重启新版 bringup。
3. 保持 `0 mm` target，只验证插件加载、激活、watchdog 回零、deactivate 和静态漂移。
4. `0 mm` 通过后才允许最低力矩限制下的单轴小位移测试。

截至本记录，未重启真机、未在真机发送 impedance effort，当前真机 JTC 保持原状态。

## 2026-07-29 17:42 CST - 真机零位移阻抗验证

在机械臂有可靠支撑的条件下受控重启 bringup，确认新版
`openarm_cartesian_impedance_controller` 可加载，并保持 JTC 使用 position
interface、阻抗控制器单独使用 effort interface。

第一次右臂 `0 mm` target 测试发现静止状态的关节速度反馈持续存在量化值，最大约
`0.0366 rad/s`，导致阻尼项产生 `0.0704 Nm` 峰值附加力矩。控制器随后增加
`joint_velocity_deadband_radps: 0.05`，重新编译并完整重启 controller manager，
确认运行时参数值为 `0.05`。

速度死区后的真机结果：

```text
target translation:               0.000 mm
actual TCP displacement norm:     0.069 mm
maximum reported effort:          0.006343 Nm
final reported effort:            0.000000 Nm
watchdog cleared:                 true
right impedance after test:       inactive
right effort interfaces:          available, unclaimed
right JTC after test:              active
post-test 5s max joint drift:      0.022 deg
```

日志：

```text
logs/cartesian_impedance_right_zero_delta_deadband_real.json
```

结论：右臂零位移激活、watchdog 回零、deactivate 和控制权释放均已通过。项目配置
继续保持 `enabled: false`，本轮没有发送非零阻抗运动；下一安全门是最低力矩下的
单轴亚毫米真机位移验证。

## 2026-07-29 18:10 CST - Cartesian Impedance 非零真机验收失败

### 新增底层保护

- 硬件新增 `impedance_mode` command interface。
- fresh 且安全的目标才允许在 `0.25 s` 内平滑降低 MIT hold gains。
- 目标超时、越界或控制器退出时自动恢复默认高增益。
- JTC 始终保持 active；实验控制器只申领 effort 和 impedance mode。
- 增加有界 Cartesian PI、逐关节 effort 限制、action-based JTC position guide。
- 执行日志增加施力窗口 TCP 峰值、目标方向投影、逐关节峰值 effort 和 JTC feedback。

### 关键真机结果

保守参数下：

```text
zero target peak TCP drift:        0.036-0.188mm
zero target final effort:          0Nm
+X 0.25mm peak projection:         +0.181mm
-X 0.50mm peak projection:         approximately 0mm
```

进一步诊断证明 `+X` 的部分响应与降增益后的自然漂移方向重合，不能算双向控制成功。
普通高增益 JTC 的关节1 `-0.2deg` 指令也完全不动。

关节1 breakaway 复测：

```text
0.002/0.004rad, both directions:   no motion
0.006rad, 0.45s positive:          +0.000381rad
0.006rad, 0.45s negative:          -0.002670rad
0.006rad, 0.25s positive:          +0.000381rad / 0.228mm TCP
0.006rad, 0.25s negative:          -0.000763rad / 0.461mm TCP
```

提高 Cartesian wrench 后首先触发了已知的关节6负向离散跳变。按辨识表限制关节6/7
effort 后进行最终测试：

```text
command:                            base -X 0.500mm
peak correct-direction motion:      0.087mm
joint1 peak effort:                 0.471Nm
joint4/6/7:                         reached configured effort limits
final effort:                       0Nm
watchdog cleared:                   true
```

结论：watchdog、限位、增益恢复和控制权切换均通过，但非零 Cartesian 控制被电机
方向相关死区、编码器量化和关节离散跳变主导，不能作为 Local VLA 或 connector
insertion 底层。继续提高力矩会先激发其他关节跳变，因此停止该路线。

已恢复：

```text
config/cartesian_impedance.yaml:    enabled=false
right impedance controller:        unloaded
right JTC:                          active
right arm final 5s drift:           0deg / 0mm TCP
```

当前右臂因辨识过程保持在新的安全静止姿态，主要关节约为：

```text
joint1: -11.901deg
joint6: -19.988deg
TCP:    [-0.06650, -0.19241, 0.10356]m
```

下一底层路线必须先解决驱动器侧最小可控增量：读取/调整 Damiao MIT 模式参数、
验证 torque feedforward 的正负方向标定，或增加高分辨率低速内环。完成前 Local VLA
只保留数据接口和离线策略，不连接真机动作输出。

## 2026-07-29 - 动态视觉悬停抓取测试与新夹爪 TCP 问题

### 今日目标

在胸部 D415 已有定位链路基础上，使用 YOLO 检测到的 `red_block` 世界坐标，
直接测试视觉计算悬停位姿，为后续单 block 视觉抓取做准备。本次只执行到悬停，
没有允许下降或闭合夹爪。

### 已执行

- 使用 `lerobot-py312` 环境运行动态视觉定位，成功检测到 `red_block`。
- 一次检测结果：

```text
world_xy:       [0.3645, -0.0903]m
workspace_z:    0.2582m
planned_hover_z:0.4182m
visual_target_z:0.4290m
```

- 启动右臂真实 MoveIt 悬停运动，使用当前姿态保持模式，未执行抓取动作。
- MoveIt 轨迹执行结束后进行了 TF 验证。

### 结果

```text
target TCP:     (0.3648, -0.0903, 0.4290)m
actual TCP:     (0.3507, -0.0931, 0.4056)m
position error: 27.5mm
allowed error:  15.0mm
```

因此程序按安全条件停止，未继续下降、未闭合夹爪，不能判定为抓取成功。

随后检查发现当前 URDF 使用默认 TCP 偏移：

```text
tcp_xyz: 0 0 0.08m
```

尝试使用笛卡尔 `+Z 20mm` 小步进进行安全悬停修正，但路径执行后的实际 TF
仍约为：

```text
(0.337, -0.090, 0.400)m
```

该结果进一步说明新打印夹爪的真实 TCP 与当前 URDF/MoveIt TCP 定义不一致，且
当前末端位姿模型不能直接用于自动下压抓取。

### 今日结论

- 胸部相机的 block 检测链路可以输出可用的动态世界坐标。
- 视觉目标生成流程可以运行，但真机 TCP 校验未通过。
- 不能在未重新标定新夹爪 TCP 前继续抓取或下降。
- 机械臂已停止在当前姿态，没有执行闭合夹爪。

### 明日计划

1. 在安全姿态下重新标定新夹爪 TCP，记录 flange/hand 到实际夹持中心的偏移。
2. 更新 URDF/MoveIt 使用的 TCP 参数，并重新启动 bringup 与 MoveIt。
3. 先验证 TCP 的多姿态位置误差，再重新执行视觉悬停。
4. 悬停误差稳定后，才恢复垂直下降、闭合夹爪和抬升流程。

## 2026-07-31 - CAN 映射恢复、双臂预抓取验证与夹爪姿态逻辑修正

### 今日目标

恢复双臂真实 CAN 映射，验证 MoveIt/RViz 与真机对应关系，并继续检查两个 raised
block 的视觉抓取姿态。今天不进行夹爪闭合或 block 插接。

### CAN 与真机启动

发现双臂 bringup 默认配置曾变为右臂 `can1`、左臂 `can0`，与项目历史记录和重力补偿
脚本中的映射不一致。已恢复并统一为：

```text
右臂: can0
左臂: can1
```

已修改：

- `/home/yjd/openarm_ws/src/openarm_ros2/openarm_bringup/launch/openarm.bimanual.launch.py`
- `docs/COMMANDS.md`

已重新编译 `openarm_bringup`，安装后的 launch 文件确认映射正确。随后启动真实 bringup，
日志确认：

```text
left_:  CAN=can1
right_: CAN=can0
gravity feedforward enabled for both arms
```

MoveIt/RViz 使用 `moveit_existing_bringup.launch.py` 连接现有控制器，没有启动第二套硬件。
用户确认 RViz 与真实左右臂已经对应。

### 视觉抓取规划验证

使用当天保存的 raised block FoundationPose 结果：

```text
blue/B: results/cad_pose_input/20260731_134551_244693
red/C:  results/cad_pose_input/20260731_134625_934471
```

规划结果：

- 左臂 B 的候选 0：MoveIt 规划成功。
- 右臂 C 的候选 2：MoveIt 规划成功。
- 其余右臂候选大多不可行。

左臂执行到 B 附近时，轨迹主体已完成，但控制器反馈在末端保持阶段超时；右臂随后
执行到 C 的旧预抓取姿态，并通过 TF 校验，位置误差约 `15.1mm`。两侧均未闭合夹爪，
未执行抓取和插接。

### 抓取姿态问题与代码修正

现场确认旧逻辑存在结构性问题：程序把 hole/face 法向同时当作夹爪接近方向，
没有区分：

1. TCP 接近 block 的方向；
2. 两指闭合方向；
3. block 的实际夹持中心。

因此 MoveIt 虽然能够规划到 block 附近，但夹爪开口方向不一定正对目标夹持面。

已修改：

```text
src/skills/grasp_face_selector.py
```

当前修改将 OpenArm 手部局部 `+Y` 作为闭合轴，将接近方向与闭合方向分离，并把侧面
抓取点改为 block 中心上方的预抓取点。代码可通过 `py_compile`，并已重新生成右臂
修正候选。

修正后的右臂候选进行 MoveIt 规划时因当前机械臂仍处于旧姿态，新的姿态约束暂时规划
失败；没有发送运动命令。旧姿态下左臂的执行结果也不能作为新逻辑验证。

### 今日结论

- CAN 映射已恢复并固定为右 `can0`、左 `can1`。
- bringup、重力补偿、MoveIt/RViz 连接均正常。
- 两个 block 的视觉姿态可以生成抓取候选，但原抓取坐标系逻辑不正确。
- 新抓取逻辑已开始修正，但尚未完成真机验证。
- 当前没有闭合夹爪，没有抓取 block，没有进行装配。

### 下次继续顺序

1. 使用修正后的抓取候选重新启动/确认 MoveIt 当前状态。
2. 在 RViz 中检查夹爪开口方向是否与 block 夹持方向一致。
3. 只执行到预抓取位，确认 TCP 与指尖中心关系。
4. 再单独测试夹爪闭合，最后才进入 block 抓取和子装配体流程。
## 2026-09-30

- Replaced the live Leader-Follower execution backend from streamed short JTC
  trajectories to `right_forward_velocity_controller`.
- The Cartesian servo now produces continuous bounded joint velocities from
  the right TCP target; it no longer integrates targets from delayed measured
  joints or overwrites JTC goals every cycle.
- Teleop startup records the active right controller, loads/switches the
  velocity controller, sends zero velocity on stop, and restores the original
  controller.
- Fixed controller-state parsing so `inactive` is not mistaken for `active`.
- Hardware validation is still required before using `--execute`; default
  dry-run behavior is unchanged.

### Follow-up: driver compatibility correction

- Read `v10_simple_hardware.cpp`: write() sends nonzero MIT Kp with a fixed
  position target and a velocity feedforward. Pure forward velocity cannot
  provide the promised sustained motion on this driver. The previous diagnosis
  of JTC alone as the proven root cause was too strong.
- Disabled activation of the velocity-only backend. Added bounded continuous
  position streaming via the existing forward position controller without
  changing or restarting the hardware driver or its gravity compensation.
- Added deadline/freshness checks, finite-value checks, speed/acceleration and
  joint limits, 20 mm TCP command lead cap, restoration verification and
  retryable cleanup. Resume discards pending movement from before the hold.
- Added a single-session lock and one-line terminal status. Added short launcher.
- 22 focused tests passed (including simulated delayed/stalled feedback,
  restoration failure, missing feedback and control deadline failures).
- Live read-only check: active right JTC, 249 feedback cycles in three seconds,
  approximately 1 ms feedback age at final sample. Right TCP approximately
  [-0.1548, -0.1938, 0.1250] m, within joint margins. The gravity-compensated
  leader is outside the model's configured joint margin; no leader commands
  are sent. No controller switch or motion was performed by this check.
- Previous status-parser change was defensive, not a confirmed fix: the old
  implementation already tested exact split tokens rather than substrings.
- Physical following speed/smoothness remains unverified until operator test.

### J4 boundary pause investigation

- Operator log confirms sustained TELEOP followed by `right command approaches
  a joint limit`. Subsequent read-only snapshot has right J4=0.02498665 rad;
  its URDF lower limit is 0 and the retained safety margin is 0.02 rad.
- Old unconstrained differential IK could request outward velocity until the
  post-integration check stopped the entire session. Added a teleop-specific
  bounded least-squares solver with distance-based velocity damping and joint
  acceleration constraints inside the solve; other Cartesian clients retain
  their existing policy. No hardware gains or URDF limits changed.
- Boundary motion can use the other joints; unreachable components remain
  constrained. Reverse motion can continue without toggling teleop. Display
  includes the affected joint IDs; out-of-margin errors now include values.
- Offline regression uses the measured boundary pose with a synthetic outward
  target (not a replay of a complete recorded trajectory). The old solver
  crosses a margin. New solver stays within limits, outward residual is about
  30.9 mm, and reversal returns within 0.8 mm of the start target without a
  reset. This is kinematic testing, not proof of physical precision.

### Left leader lockup: CAN link failure

- After the next operator trial, left can1 was confirmed BUS-OFF, NO-CARRIER,
  operstate DOWN, bus_off=1, restart_ms=0. Two reads had identical RX=4050570
  and TX=4050677 packet counts. Right can0 remained ERROR-ACTIVE with carrier.
- All left arm joint command interfaces were unclaimed, and startup log confirms
  left measured-position gravity compensation enabled. Controller switches in
  the bringup log affect only the right arm. This is not evidence of a left JTC
  unexpectedly taking over.
- Kernel reports repeated `peak_usb ... can1: unhandled msg type 0x04 (4): ignored`.
  The trigger (wiring, power, adapter or driver) is not established. Do not
  automatically restart this bus while the running driver has cached commands.
- The right teleop pause reason was TCP command lead >20 mm, distinct from the
  earlier joint-limit pause. Full time-correlated motor/CAN data is unavailable;
  do not claim the link failure caused every previous tracking problem.
- Driver read() republishes cached motor states without per-motor receive age
  checking. A fresh joint_states receipt alone is not sufficient evidence of
  fresh hardware data. Added CAN carrier/type/operstate checks before execute,
  enable and each command. Loss pauses following even if ROS still publishes.
- Stopped the paused teleop process (SIGINT), leaving bringup and CAN untouched.
  Added Q handling before state checks and suppressed identical repeated fault
  messages so a failed link does not prevent the operator from quitting.
- This guard detects link loss, not individual silent motors on an otherwise
  live bus. Per-motor freshness and motor fault reporting remain driver work.

### Restart and soft-margin startup

- After USB reconnection restored CAN-FD settings (1/5 Mbps) and confirmed fresh
  replies from all eight motors on each bus before restarting bringup. Passive
  monitoring after startup confirmed both links ERROR-ACTIVE with continuous
  replies. Left leader gravity compensation and right JTC hold are enabled;
  automatic return-to-zero is disabled. The underlying BUS-OFF trigger remains
  unresolved.
- Restarted hanging posture has right J4 approximately 0.01011 rad: within
  URDF limits but inside the 0.02 rad soft margin. Corrected the solver to allow
  holding or inward retreat from such a starting pose, with zero outward
  velocity allowance. Hard limits remain enforced. No automatic posture move.
- Added regression for hold/inward/outward motion from this measured pose;
  32 focused tests passed. Physical teleop remains operator-enabled.

### Feedback-aware target progression

- Operator's next pause was the 20 mm sent-command/actual TCP lead check, with
  both CAN links up. Replaced immediate cancellation of an over-leading next
  candidate with feedback-aware slowing starting at 40% of the lead allowance.
  A candidate outside the allowance is not sent; the last bounded target is
  retained without accumulating unsent joint targets, allowing catch-up in
  the same TELEOP session. Joint lead (0.08 rad) and TCP lead (0.02 m) limits
  are unchanged. Persistent lag with no measured progress for three seconds,
  external deviation beyond the bounds, stale state, and bus loss still stop.
- Removed the competing stall heuristic based on distance to the moving human
  goal. Stall now uses progress of actual joints/TCP relative to sent commands.
- Raw recorder action labels now use FK of actually sent joint position
  commands, separately from geometry_goal_tcp and measured right_actual_tcp.
  This changes action_source metadata; do not silently mix older goal-based
  demonstrations with these command-based demonstrations.
- Added per-session JSONL diagnostics containing geometry goals, sent joint/TCP
  targets, measured joints/TCP and speed scale even when not recording demos.
- 34 focused tests passed, including temporary frozen feedback followed by
  catch-up without controller switching, permanent stall and external deviation.
  This validates software behavior, not real-world tracking precision.

### 6D leader-follower teleop for local attach

- Operator trial showed two remaining blockers for Local ATTACH collection:
  right-arm following paused after larger leader motions, and the follower
  orientation stayed fixed because `translation_only=true` and
  `orientation_enabled=false`.
- Added relative orientation mapping to `PoseMapper`. The target orientation is
  now computed from the leader's rotation relative to the episode reference,
  conjugated by the configured mirror/task mapping matrix, and applied to the
  follower reference. This keeps the "left arm as spatial proxy" behavior while
  avoiding Euler-angle copying.
- Enabled 6D mapping by default in `config/teleop_leader_follower.yaml`.
  `--translation-only` still exists as an explicit fallback.
- Retuned teleop for real following instead of small diagnostic motion:
  target step is 8 mm / 4 deg, max TCP speed is 0.18 m/s, max angular speed is
  0.28 rad/s, max joint speed is 0.60 rad/s, command lead is 60 mm, and hard
  deviation guards are 200 mm / 0.55 rad.
- Changed command-lead handling so ordinary lag holds the last bounded command
  and waits for feedback instead of immediately pausing. Hard deviation,
  stale feedback, bus faults and persistent no-progress stalls still stop.
- Started a new desktop session titled `OpenArm Teleop - 6D Attach`, logging to
  `logs/teleop_6d_attach.log` and
  `logs/teleop_feedback_20260930_164004.jsonl`.
- 36 focused tests passed. Hardware tracking of the new tuning still needs the
  operator trial; do not mix today's pre-6D demos with future 6D command-action
  data without marking the dataset version.

## 2026-10-09 - Stock-gripper gravity hold and bringup

- A right-arm high-hover trajectory reached only approximately
  `(0.232, -0.213, 0.448) m` instead of `(0.278, -0.196, 0.500) m`.
  Right JTC aborted at goal-time tolerance with joint 1 position error
  `0.085 rad` against a `0.060 rad` limit. After the abort, joint 1 settled
  about `0.103 rad` below its hold reference. Gravity feedforward was disabled.
  No descent, gripper close, or grasp was attempted.
- After the operator power-cycled the robot, the old ROS bringup was still
  running and commanding the previous elevated pose while the right arm was
  physically down. Stopped that old launch before restarting anything. Direct
  state-only CAN queries then confirmed 8/8 motors on each bus, right `can0`,
  left `can1`, both at their current down-hanging positions.
- The former bringup gravity URDF modeled each hand at `0.572051 kg`. The
  existing stock-hand gravity generator used a `0.422051 kg` hand-and-fingers
  aggregate for the right arm. Extended it with `--both-arms` and generated
  `generated/v10_bimanual_stock_gravity.urdf`; both hands use the same stock
  aggregate. This is a gravity-only candidate, not a measured payload
  calibration. `check_urdf` passed and two focused generator tests passed.
- Offline KDL gravity estimate at the elevated failure pose was `7.47 Nm`
  (former model) versus `7.23 Nm` (stock candidate) for right joint 1; motor
  feedback was about `7.3 Nm`. The model difference alone does not explain
  earlier upward motion. At the rebooted hanging pose, stock-model right-joint
  gravity demand was about `-1.0 Nm`.
- Restarted bringup with `return_to_zero_on_activate:=false`, stock candidate
  gravity URDF, `gravity_compensation_enabled:=true`, scale `0.50`, ramp `8.0 s`,
  right `can0`, left `can1`. Launch log confirmed both gravity dynamics loaded
  and both JTCs active. No new motion goal was sent. Read-only hold tests:
  right 15 s maximum joint drift `0.000 deg`, TCP drift `0.000 m`, joint 1
  target/actual error about `0.022 deg`; left 10 s maximum joint drift
  `0.022 deg`. These tests cover only the hanging posture. Elevated static
  hold and two-trajectory handoff remain unverified; do not resume table
  approach or grasp on this evidence alone.

### Returned table and first 50 mm cube grasp approach

- The physical table was returned. D415 detected one red cube. With the old
  July eye-to-hand file, the fitted table differed from the legacy plane by
  +68 mm and 10.2 deg. With the Oct 8 session-004 candidate external pose,
  the difference was +38 mm and 2.2 deg. The candidate is still not activated
  or base-frame verified; these are provisional measurements.
- The Oct 8 candidate observation placed the cube center near
  `(0.283, -0.186, 0.340) m` in base coordinates, but flagged the base frame
  unverified and cube yaw uncertainty at 45 deg. The cube was near the right
  edge of the chest-camera image.
- A temporary MoveIt table box covered the observed ROI with 12 mm vertical
  margin: x `[0.08, 0.83]`, y `[-0.45, 0.45]`, top z `0.34 m`. This checks
  only the observed ROI, not every physical table edge.
- Planned and executed right-arm low -> side-high -> front-high, each from
  measured joints and with the temporary table box. Both JTC goals succeeded;
  endpoint maximum joint errors were 1.92 and 2.75 deg. The right hand/TCP
  projected outside the chest-camera image at front-high, so the calibration
  and physical grasp center could not be visually confirmed there.
- At front-high the JTC held a joint-4 reference/actual difference of about
  0.042 rad. The arm was not lowered or closed onto the cube. Planned and
  executed front-high -> side-high -> low, with successful goals and a final
  low endpoint maximum joint error of 0.71 deg. MoveIt was stopped; bringup
  remains running.
- The static gripper overlay now supports `--ros-joints`: it samples current
  ROS right joints before and after imaging while bringup owns CAN and rejects
  motion over 0.5 deg. The live low-pose test passed with zero joint change.
- Next physical grasp prerequisite: an in-frame gripper observation and
  physical grip-center/clearance check using the stock hand, followed by a
  staged approach with fresh cube pose and table collision geometry. Do not
  reuse the old 20 mm template grasp or descend from the unverified high pose.

### 2026-10-12 Bounded Residual Position Compensation

- Restarted stock-gripper bringup after CAN-FD initialization and 8/8 motor
  replies on each bus. Right CAN0 / left CAN1 mapping retained. Right joint1
  gravity ceiling 8 Nm remains an explicit test setting; left remains 6 Nm.
- Recovered Oct10 joint4 reverse-test results and reproduced joint6 approach
  hysteresis: same middle target differed by about 1.4425 degrees depending
  on direction, despite correct CAN target delivery.
- Added default-disabled right position integral correction to motor torque.
  Each joint has torque/slew bounds; deadband, large-error and moving-target
  integration guards; mode-switch/lifecycle reset; effort/leader exclusion.
  Motor state timestamps freeze additional correction during stale feedback.
  This is not a complete feedback-loss stop mechanism and not a total torque
  limit. Limits/gains are documented in BOUNDED_POSITION_TRACKING.md.
- Built hardware, CAN, description, bringup and dependent teleop binaries.
  Standalone C++ control checks passed; 27 focused Python regressions passed.
  Enabled right compensation only after user confirmed both arms supported.
- Joint6 same-target direction difference reduced to about 0.0437 degrees.
  Final FK TCP error 0.847 mm. One 8-second plateau still had 0.325-degree
  joint error; retain settling-time observations, not just final success.
- Joint4 low-posture plateau median errors +0.159/-0.172/-0.037/+0.022 deg;
  final FK TCP error 1.877 mm. No elevated motion or grasp performed.
- Added collision-checked probe_jtc_joint_response.py with plateau metadata
  and integral-torque recording; exact plan executor logs correction torque.
  Added start_visual_grasp_bringup.sh for repeatable guarded startup.
- Generated and densely checked the next lift plan, but did not execute:
  current chest image still shows a table and today's path clearance requires
  operator confirmation. Arms remain holding low posture, bringup integral
  enabled and MoveIt attached. Full elevated/continuous/contact acceptance
  remains incomplete; do not label the physical grasp problem fully repaired.

### 2026-10-12 Elevated Arrival Validation Follow-up

- After operator confirmed clearance, executed collision-checked elevated
  tests. The strict 0.50 m hover failed with joint5 at its model limit;
  did not raise joint5 torque to force through a possible end stop.
- Added Cartesian goal joint margins and saved-path margin validation.
  Executor now checks FK arrival against both planned and requested XYZ,
  requiring 3 mm / 2 degree acceptance continuously for 3 seconds.
- Revision 2 raised only joint3 integral ceiling from 0.75 to 1.75 Nm.
  Supported restart completed; no motor KP/KD increase. C++ checks and
  33 focused Python regression tests passed.
- Margin-safe hover at [0.30855, -0.15594, 0.44] m passed: requested-position
  error 1.194 mm, rotation tracking error 0.167 degree. Peak joint3 residual
  torque was 1.450 Nm. Height, orientation tolerance and IK solution changed
  from the failed strict hover; this is not a same-pose ablation.
- Settling required about 23 seconds beyond the initial 12-second post-result
  recording. Fast tracking and contact performance remain unvalidated.
- Entire subsequent 25-second hold passed (1599 samples): maximum tracking
  error 2.487 mm, requested-position error 2.369 mm, rotation error 0.568 deg;
  final tracking error 0.891 mm. Joint3 moved 0.262 deg; maximum TCP movement
  from the first sample was 3.603 mm. Do not claim zero drift.
- Raw logs: 20261012_integral_v2_hover44_execution.json and
  20261012_integral_v2_hover44_long_hold.json. Bringup remains active, holding
  the elevated observation pose. No descent, grasp closure or attachment
  performed. Physical grip-center verification remains required.

### 2026-10-12 Hanging Restart and Cube Pregrasp

- User returned arms to hanging posture by power cycling. Stopped the old
  bringup/MoveIt, confirmed both CAN buses had 8/8 normal motor replies,
  and restarted stock-gripper bringup with measured-position holding.
  MoveIt/RViz opened; measured table box restored with 15 mm top margin.
- User judged the nominal contact-center projection approximately aligned.
  This is a coarse visual check, not physical millimeter-level calibration;
  grasp_center_verified remains false and the execution offset remains null.
- Rejected the old outward waypoint because its wrist-joint margin was too
  small. Generated fresh two-stage outward lift instead. Dense checks used
  341 and 124 samples respectively, with margin guards and table collision
  checks. Arrival tracking errors were 2.688 and 1.230 mm.
- Preserving the original vertical wrist pose while translating to the cube
  yielded only 59% Cartesian completion and approached joint6's lower limit.
  Never executed that partial path. A further fixed-orientation height goal
  also failed planning; no commands sent for it.
- Added a 110 mm cube obstacle around the measured 50 mm source cube,
  representing 30 mm positional uncertainty on each side. The original
  yaw-180 pregrasp path collided with this obstacle and was rejected.
  Replanned with it present, then checked 404 interpolated samples: none
  collided. Minimum nominal fingertip-to-table-plane clearance was 44.47 mm.
  This is modeled clearance, not independent physical metrology.
- Executed only the guarded pregrasp path, 36 s plus hold. It involves
  roughly 111 degrees of joint2 change, not a small local adjustment.
  Requested-position arrival error 2.342 mm, tracking error 1.734 mm,
  orientation tracking error 0.294 degree; continuous stable gate passed.
- Fresh static projection gives nominal grip center approximately
  [0.267162, -0.130122, 0.413206] m, about 79 mm above the observed cube
  center. Model-based XY difference about 1.25 mm. No descent or gripper
  open/close command sent. Right arm remains holding pregrasp; left unchanged.
- Logs: 20261012_outward_lift_fresh_execution.json,
  20261012_outward_high_margin_execution.json,
  20261012_pregrasp_cube_guarded_execution.json,
  20261012_pregrasp_contact_projection.png. Inflated source obstacle remains
  in MoveIt; do not blindly reuse this uncertainty box for intentional contact.

### Physical Pregrasp Acceptance Failed

- Operator reports 30-40 mm tabletop fore/aft misalignment, not a height or
  lateral error. Two photographs using a stacked-cube reference show visible
  tool tilt. Reported 15-20 degree angles are uncalibrated estimates, not
  quantitative orientation measurements. Do not infer a Cartesian correction
  or joint zero offset directly from these photographs.
- Live robot_state_publisher and MoveIt right-arm kinematic transforms match
  generated/v10_bimanual.urdf. Model tool tilt is about 2.4 degrees from base
  vertical and 7.5 degrees from the active measured table normal. The planned
  approach used base vertical, not the table normal; this is a separate
  planning discrepancy from a possible physical/model attitude mismatch.
- Read-only 3-second feedback check: joint7 feedback-minus-reference about
  -0.062 degree, model rotation tracking error 0.259 degree. This does not
  explain a physical 15-20 degree discrepancy through tracking error alone,
  but does not exclude encoder-zero, installation or model errors.
- Pregrasp physical acceptance is NOT passed. Grasp-center config remains
  unverified; no descent, closure, wrist adjustment or gain/extrinsic change.
  Stacked reference cubes are new, unmapped obstacles beside the gripper;
  no motion tests until the updated workspace is accounted for.
- Diagnostic: logs/20261012_physical_attitude_mismatch.json. Next priority:
  quantitative physical tool-axis verification, distinct from curved finger
  outlines, and checks of base/table orientation and wrist/tool transforms.

### Table-normal Attitude Diagnostic

- Operator removed the reference stack. Fresh chest image shows partial cube
  occlusion; no valid fresh cube center, so no grasp-position correction or
  descent was attempted. No change to camera extrinsics or joint zero offsets.
- MoveIt Cartesian attitude interpolation returned an incomplete path and was
  rejected. A local numerical IK solution aligned tool +Z with negative table
  normal at the same model TCP position. Largest joint change 7.51 degrees.
  Interpolated path checked at 45 samples with joint margins, table and source
  cube obstacles: no modeled collision; ideal TCP excursion 0.409 mm.
- After user explicitly requested execution, rechecked fresh start and all
  collision samples, then executed 16 s plus 6 s hold. Arrival gate passed
  continuously: requested-position error 2.442 mm, rotation tracking 0.326 deg.
- Subsequent read-only sample: model tool/table-normal angle 0.395 degree and
  TCP difference from original model reference 2.863 mm. These are feedback/FK
  results, not independent physical attitude or grip-center measurements.
- Opened fresh static image 20261012_table_normal_after_projection.png. Right
  arm holding; no grasp descent or gripper action. Physical attitude and grasp
  center remain unverified pending the operator's real-view comparison.
- Raw logs: 20261012_table_normal_attitude_diagnostic_execution.json and
  20261012_table_normal_after_assessment.json.

### Gripper Opening and Moved-Cube Relocalization

- Opened the right stock gripper in the high hover, command joint position
  0.035 m via slow_gripper_action.py. No closing or grasp descent sent.
- Operator moved the source cube. Previous cube-targeted grasp plans are
  obsolete; no old cube position used as a motion target after this report.
- Initial fresh images had an occluded cube and multiple overlapping YOLO
  boxes. Existing 50 mm geometry gates rejected all centers. Combining saved
  depth samples also failed the unchanged size gate; did not relax it.
- Used upward-only visibility retreats from current joint feedback, preserving
  model orientation. The first and second 60 mm lifts had 84 and 80 dense
  collision samples and monotonic model TCP height; FK XY excursions below
  2 mm. Both arrival checks passed, with tracking errors 2.494 and 2.295 mm.
- During unknown-source-position retreat, a temporary 250x250x110 mm exclusion
  region was used around the previously observed source area. It was not a
  claim that the moved cube center was known. No downward path used it.
- After the second lift, two fresh captures each produced exactly one valid
  cube. Top footprint about 45x51 mm; center repeatability difference 0.615 mm.
  This is repeatability only, not independent absolute camera accuracy.
- Latest center: [0.266887, -0.124804, 0.333671] m in openarm_body_link0.
  Replaced the temporary scene region with a 120 mm uncertainty box centered
  at the newly observed cube. Snapshot logs/latest_relocalized_cube50.json
  records source images, timestamp, old-plan obsolescence and grasp gate false.
- Right arm is holding high, gripper open; left unchanged. Physical grip center
  remains unverified. No actual grasp attempted. Fresh image opened for user.
- Logs: 20261012_cube_relocalized_after_lift2.json,
  20261012_cube_relocalized_lift2_confirmation.json,
  20261012_cube_visibility_lift2_execution.json. Do not interpret this
  relocalization record as authorizing intentional source contact.

### Open-gripper Inspection Descent

- User requested lowering to inspect alignment. Explicitly limited the action
  to an open-gripper inspection hover, not a contact/closure grasp attempt.
- Kept current model orientation and XY, solving nearby IK at 20 mm height
  intervals. TCP descended about 120 mm to Z=0.435 m. Dense path used 166
  collision samples, joint margins and the updated table/source scene.
  Modeled XY excursion 0.143 mm; nominal fingertip clearance above the 50 mm
  cube top remained at least 46.08 mm. This is modeled, not measured clearance.
- Executed 24 s plus hold. Continuous arrival check passed: position tracking
  error 1.668 mm, rotation tracking error 0.235 degree. Right arm holding,
  gripper remains open, left unchanged. No closure or lower motion command.
- Opened fresh static image 20261012_open_gripper_inspection_hover.png.
  Physical fore/aft alignment and grip center still require real-view
  confirmation; no grasp success or physical pose accuracy claimed.
- Raw execution: 20261012_open_gripper_inspection_descent_execution.json.

### Persistent Physical Alignment Error: Read-only Diagnosis

- Operator confirms about 40 mm fore/aft error at the inspection hover.
  Physical alignment failed; no further descent or closure sent. Encoder/FK
  arrival success must not be interpreted as physical grasp accuracy.
- Queried D415 current 640x480 color intrinsics: fx/fy/ppx/ppy and dimensions
  exactly match the active calibration. Intrinsics mismatch is not supported.
  Raw check: 20261012_grasp_offset_intrinsics_check.json.
- Added check_stock_hand_mesh_alignment.py: reads fresh live TF for wrist,
  hand and both fingers (including current prismatic/mimic opening), overlays
  stock collision meshes, and rejects arm/gripper motion during imaging.
  It never sends robot commands or marks physical alignment verified.
  Two focused tests passed for STL/scale transforms and gripper-motion guards.
- D415 twice timed out on frame acquisition. Reset only camera device serial
  035622061159 via the SDK; CAN/controllers were not restarted. Fresh image
  acquisition recovered. Camera mounting/extrinsics were not changed.
- Fresh mesh overlay visibly fails to coincide with the real distal assembly.
  This is qualitative evidence, not a measured correction or root-cause proof.
  Visual DAE and collision STL distal finger extents are broadly consistent;
  do not claim the mismatch is simply a different collision finger model.
- Full overlay: 20261012_stock_hand_full_mesh_overlay.png/json. Need independent
  identifiable wrist/tool reference features to distinguish joint-zero,
  installation-transform and extrinsic errors. No fixed 40 mm compensation,
  gain change, extrinsic overwrite or zero-offset adjustment performed.

### Stepwise Diagnosis: Upstream Versus Tool Projection

- Checked active extrinsic representations: translation agrees with matrix
  to about 1e-12 m, quaternion/matrix rotation agrees to about 1e-11 degrees,
  and matrix rotation is orthonormal. This checks serialization consistency,
  not physical calibration correctness.
- Extended the read-only overlay to include link5/link6 and same-frame raw,
  parent-wrist, last-wrist and hand/finger panels. Off-image triangles are
  excluded from the displayed count. Two focused tests passed; live capture
  and before/after stationary guards passed without a robot motion command.
- Current panels qualitatively show distal wrist projection mismatch as well
  as hand/finger mismatch. Parent wrist is partly clipped at the image edge;
  there are not yet sufficiently visible identifiable upstream reference
  features to locate the onset of error. Do not conclude joint7 zero or camera
  extrinsic error from this view alone, nor fix only the grip-center offset.
- Opened logs/20261012_wrist_chain_alignment_split.png. JSON snapshot and
  component data: logs/20261012_wrist_chain_alignment.json. No model, gains,
  zero offsets or calibration values changed; arm holding, gripper open.
# 2026-10-12: Cleared-Workspace Wrist Observation

- User confirmed remaining objects do not obstruct the observation move.
- Removed only the obsolete `source_cube50_uncertainty` scene object; retained the conservative table obstacle and self-collision checks.
- Checked 120 joint-path samples, explicit 0.1 rad joint margins, and modeled TCP height 0.430-0.435 m before execution.
- Executed the saved observation path over 24 s plus hold. Executor completed with endpoint joint error 0.22 deg. This is model feedback, not physical alignment verification.
- Right gripper remained open; no grasp, contact, calibration change, or joint-zero correction was performed.
- Captured same-frame raw/parent-wrist/last-wrist/tool panels and opened the image window. Distal wrist and tool projections remain visibly displaced from the physical parts; root cause remains unresolved. Parent wrist is still partly clipped.
- Artifacts: `logs/20261012_wrist_observation_plan.json`, `logs/20261012_wrist_observation_execution.json`, and `logs/20261012_wrist_observation_overlay_split.png`.

# 2026-10-12: Remounted Board Cross-Pose Diagnosis

- Added offline `scripts/diagnose_joint_zero_offsets.py`, with fixed J1/J7 gauges, to compare internal J2-J6 constant-zero hypotheses jointly with camera/mount transforms. Synthetic offsets were recovered and batched FK matched the existing chain exactly. No hardware or runtime calibration parameter changed.
- Current seven-pose data: single J5 hypothesis +8.581 degrees reduced leave-one-out mean position error from 12.204 to 9.256 mm. Historical 30-pose fit plus eight independent validation poses: J5 hypothesis +6.142 degrees reduced validation mean position error from 9.225 to 6.940 mm and mean orientation error from 2.271 to 1.453 degrees. These are consistent leads, not verified motor-zero corrections. Reports: `logs/20261012_joint_zero_hypotheses.json` and `logs/20261012_historical_joint_zero_hypotheses.json`.

# 2026-10-13: Right Wrist Mechanical Zero Check Startup

- On startup both CAN interfaces were down and no hardware/ROS/gravity processes were running. Operator confirmed right arm supported. Opened terminal for password-protected CAN-FD configuration followed by stock right-arm gravity compensation; confirmed process running and fresh feedback. No return-to-zero motion or motor zero write.
- Direct-CAN gravity process uses right/can0 and `generated/v10_bimanual_stock_gravity.urdf`; do not start ROS hardware concurrently on this interface. Console log: `logs/20261013_zero_check_gravity_console.log`.
- Chest D415 read-only snapshot succeeded with 17 detected ChArUco corners; board partially clipped in startup scene. Saved `logs/20261013_startup_scene.png`.
- Startup J5 feedback approximately -93.49 degrees versus nominal URDF lower limit -90 degrees. This is only a discrepancy, not proof of a mechanical end stop or exact zero bias. Opened read-only J5 monitor to support gentle operator-controlled mechanical reference checks.

- Wrist test 07 was not an isolated J6 motion: J6 +17.617 degrees, J4 +7.628 degrees, J7 +1.530 degrees and J1 -0.940 degrees. Full-model versus camera rotation magnitude was 10.988 versus 10.340 degrees (difference 0.648 degrees). Mount disagreement from test06 was 12.174 mm / 1.105 degrees, with 12/12 detections and 0.273 px reprojection RMSE. Do not infer that J6 alone passed calibration.
- Joint seven-pose diagnostic fit retained 2.206-12.912 mm position residuals. Leave-one-pose-out errors reached 20.183 mm; fitting the first four poses and testing the last three reached 20.782 mm. A candidate fixed-camera transform is therefore not sufficiently supported for deployment. No calibration or robot parameter changed. Results saved in `logs/20261012_board_seven_pose_diagnostic.json`.

- Wrist test 05 from return04: J7 changed -6.645 degrees, J1 +0.940 degrees, other changes below 0.285 degrees. Full-model relative rotation 6.831 degrees versus observed board 6.668 degrees; magnitude difference 0.163 degrees, inferred mounting disagreement 4.009 mm / 0.386 degrees. This tests local relative motion, not absolute zero calibration; rotation magnitude alone does not establish direction correctness.
- Requested neighboring-wrist test 06 actually isolated J5 (-9.967 degrees), while J6/J7 did not change. Full-model relative rotation 9.955 degrees versus board 9.599 degrees; magnitude difference 0.356 degrees, mounting disagreement 8.112 mm / 0.468 degrees. Do not report this as a J6 test. Both captures had 12/12 detections. Artifacts: `logs/20261012_board_wrist_test05.json` and `logs/20261012_board_wrist_test06.json`, plus annotated PNGs.
- Opened a read-only live joint monitor highlighting J6 to disambiguate the next manual adjustment. Gravity compensation remains in its original separate control terminal; monitor sends no robot commands.

- Return pose 04: 12/12 board detections, 0.249 px reprojection RMSE, 0.115 mm within-capture translation spread, depth-minus-PnP 0.736 mm. Inferred hand-to-board disagreement from pose 01 decreased to 6.800 mm / 1.788 degrees. The return was not an exact repeat: model hand displacement remained 52.201 mm / 18.172 degrees, so this cannot prove absence of mounting slip or hysteresis.
- Four-pose diagnostic fit of camera and remounted-board transforms gave 2.447-6.189 mm translation and 1.056-2.654 degree rotation residuals. Leave-one-pose-out tests gave 8.498-10.841 mm and 1.575-3.934 degrees. Candidate camera transform moved 64.427 mm / 6.557 degrees from active extrinsic; it was NOT applied. These limited-data fits do not identify the error source.
- Artifacts: `logs/20261012_board_remount_return04.json`, corresponding PNG, and `logs/20261012_board_four_pose_fit_diagnostic.json`. Next useful experiment is an isolated small wrist-joint motion with unchanged board attachment, recording all joints to verify whether the intended isolation was achieved.

- Pose 03 captured read-only after operator repositioning: 12/12 detections, reprojection RMSE 0.223 px, maximum camera translation spread 0.115 mm, median depth-minus-PnP -1.589 mm.
- Pose 03 versus pose 01 inferred mounting disagreement: 38.892 mm / 6.639 degrees; versus pose 02: 15.862 mm / 3.002 degrees. Model and observed rotation magnitudes from pose 01 differ by 3.949 degrees (30.458 versus 34.407 degrees).
- Cross-pose inconsistency repeats despite stable within-pose detections. This does not establish its cause or independently validate either camera extrinsics or robot kinematics. Requested a return-near-pose-01 capture to examine repeatability before changing parameters. Saved `logs/20261012_board_remount_pose03.json` and matching annotated image.

- Automatic observation-attitude planning was stopped on operator request; no new attitude trajectory was sent.
- With operator supporting the arm, deactivated only right JTC/gripper controllers and moved right hardware to unconfigured. Left hardware remained under ROS control. Started the existing `gravity_comp` executable on right/can0 with stock-gripper gravity URDF in an interactive terminal; it provides h hold, u unlock, c close. Do not reactivate right ROS hardware while this direct-CAN process runs.
- Operator remounted the board and manually held two different poses. Both read-only captures detected the board in 12/12 evaluated frames; camera intrinsics were checked on pose 02 and arm changes during each capture were below 0.5 degree.
- Pose 01: reprojection RMSE 0.327 px, maximum translation spread 0.210 mm, median depth-minus-PnP 1.932 mm. Pose 02: 0.163 px, 0.101 mm, -0.871 mm. These measure short-term detection consistency, not absolute calibration accuracy.
- Under the existing extrinsic, inferred hand-to-board transforms disagree by 24.180 mm and 3.692 degrees. Remounting invalidates the old hand-to-board transform; it was not used as independent ground truth.
- Between poses, model hand rotation magnitude is 20.680 degrees and mean observed board rotation magnitude is 23.401 degrees. The 2.721-degree magnitude difference is invariant to a fixed camera extrinsic, but board slippage, vision errors, state timing, and robot kinematic errors remain possible. Two poses cannot identify the root cause or justify a calibration correction.
- Saved `logs/20261012_board_remount_static.json` and `logs/20261012_board_remount_pose02.json` with corresponding annotated images. No extrinsic, joint zero, or grasp-center parameter was changed.

## 2026-10-13 - Guarded Wrist Homing Tool

- Operator-reported J5 stop captures: -93.493056 and +85.056278 degrees, span 178.549334 degrees, midpoint -4.218389 degrees. Measurements saved in `logs/20261013_j5_manual_stop1.json`, `logs/20261013_j5_manual_stop2.json`, and `logs/20261013_j5_mechanical_midpoint_check.json`. Contact and stop symmetry remain assumptions pending automated repeat measurement.
- Generated inactive `generated/v10_bimanual_j5_midpoint_candidate.urdf`; FK matches original with additive J5 offset +4.218389 degrees and double correction is rejected. Historical independent validation mean position error changed from 9.225 to 7.257 mm, recent leave-one-out mean from 12.204 to 9.330 mm. No candidate deployed. Report: `logs/20261013_j5_midpoint_candidate_validation.json`.
- User requested a reusable automatic mechanical-reference zero tool and removed the board. Added `src/calibration/guarded_homing.py`, `src/calibration/homing_hardware.py`, `scripts/guarded_zero_calibration.py`, config, terminal launcher, and documentation. Archived old homing source with execution disabled; original filename now forwards to the guarded entry point.
- Reviewed legacy faults: cached Motor copies do not receive new feedback; J1/gripper enum alias; unbounded stop search; computed zero target unused before set_zero_all. New tool uses independent timestamped CAN feedback and SDK command APIs, repeated low-speed stop contacts, travel/timeout/torque/temperature checks, nonselected-joint motion checks, computed-zero arrival verification, and optional selected-only zero writes with coherent re-enable. Abort holds instead of silently disabling the arm.
- Default measurement is J5; wrist profiles J5/J6/J7 exist. J1-J4 are explicitly unavailable pending verified references/preparation. No claim of validated full-arm automatic calibration. Legacy J2 reference conflicts with the model.
- Validation: 18 focused simulation/hardware-boundary tests passed; 26 arrival/planner regressions passed with pytest plugin autoload disabled due to environment incompatibility. KDL FK matched existing chain to 6.7e-16 and gravity matched potential gradient to 4.95e-9 Nm. Compatibility CLI dry run and competing-writer refusal passed. Python/shell syntax checks passed.
- Fixed URDF loader to pass bytes into the XML parser, allowing generated files with encoding declarations. No calibration motor command sent during implementation. Existing gravity process retained; supervised hardware measurement still pending operator support/clearance confirmation.

## 2026-10-13 - J5 Hardware Zero Completed

- After operator support/clearance confirmation, sessions 001-003 exposed a KDL chain lifetime issue, static-friction arrival timeout, and noisy raw velocity falsely rejecting a stationary arm. Fixed chain ownership, bounded command-error integration, and position-history/stationary-window checks. Failed sessions did not write motor zero.
- Session 004 completed repeated J5 contacts on both ends, verified return to the computed midpoint, and wrote zero to right motor J5 only. Measured span was 180.97 degrees; encoder midpoint was -3.0903 degrees. Successful measurement took approximately 104 seconds. Log: `logs/20261013_j5_auto_session004.json`.
- Motor-zero feedback verified; subsequent two-second passive capture remained at approximately -0.01093 degrees with enabled status throughout. Saved `logs/20261013_j5_after_zero_feedback.json`. Calibration process remains holding the arm.
- Latest focused homing/hardware tests: 21 passed. J6/J7 and J1-J4 have not been calibrated in this run. Visual grasp and camera extrinsics are not yet revalidated. Do not deploy the old inactive J5 software-offset candidate on top of the new firmware zero.

## 2026-10-13 - J6 Measurement Attempt, Not Calibrated

- Operator authorized proceeding with J6/J7. Session 005 detected one J6 negative contact, then backoff timed out; no zero written. Session 006 refused startup before enabling because the single-packet raw velocity check reported motion. Replaced that startup gate with a fresh 0.4-second position-range check (0.15-degree threshold), retaining refusal for real movement.
- Added throttled move-stage command/position/velocity/torque traces. Session 007 showed J6 stopped with its command at the existing 2-degree lead bound; movement-stage drive was insufficient. Paused rather than writing zero.
- Separated move gains (24/0.4) from unchanged stop-search gains (12/0.2), retaining speed, lead, torque, and travel guards. Added positive/finite gain validation and move gain/lead versus torque-abort validation. Added a phase-selection regression; focused suite: 22 passed.
- Session 008 successfully backed off and repeated the negative J6 contact near -44.59 degrees. Opposite-direction search then stalled near that side despite increasing command up to the lead bound. Operator-pause command sent by agent; process remains holding measured pose. No J6 or J7 result/zero write; J5 correction remains intact. Logs: `logs/20261013_wrist_auto_session005.json` through session 008.
- Remaining issue is physical reverse-search tracking under current gravity/search control, not a completed zero estimate. Do not bypass the two-sided measurement requirement or increase stop force without further diagnosis. Camera/grasp validation still pending.

## 2026-10-13 - J6 and J7 Zero Completed

- Continued after operator instruction. Corrected opposite-side transition: the previous side already ends backed off, so do not move back toward that stop before reversing. Added regression for six move phases and four seek phases.
- J6 search gain now uses a joint-specific 24/0.4 profile to prevent loss of drive when switching from move to reverse search. Speed 5 degrees/second, command lead 2 degrees, torque abort 2.5 Nm, travel/contact/repeat checks remain unchanged. Gain/lead PD bound is approximately 0.84 Nm (not a total torque guarantee). Joint overrides now validated for finite positive values and gain/lead versus abort threshold.
- Session 009 completed both sides twice and verified computed zero for J6 and J7. J6 measured span 91.605 degrees, encoder-zero offset +1.200219 degrees; J7 span 180.812 degrees, offset -0.862803 degrees. Both selected-only motor-zero writes acknowledged with near-zero fresh feedback. Log: `logs/20261013_wrist_auto_session009.json`.
- Three-second passive feedback capture after writes: mean J5 -0.01116, J6 -0.03279, J7 -0.03326 degrees. All sampled statuses enabled, temperatures 31-33 C, per-joint range at most 0.022 degrees. Saved `logs/20261013_wrist_after_zero_feedback.json`.
- Focused tests: 22 passed. Right arm remains in continuous measured-position hold with pause monitor available. J1-J4 untouched. Wrist encoder calibration is completed under configured mechanical-reference assumptions; physical model alignment and chest-camera/grasp validation still required. Do not apply old wrist-offset candidates on top of firmware correction.

## 2026-10-13 - Post-Zero Vertical Pose Check Prepared

- Operator confirmed workspace clear and supported right arm for the direct-CAN-to-ROS handoff. Calibration writer exited via supported-disable command; stock-gripper visual-grasp bringup and existing-bringup MoveIt/RViz started in desktop terminals. All five controllers active. Two-second ROS feedback check stable (maximum range 0.022 degrees).
- J4 remained approximately -4.16 degrees against model lower bound zero. MoveIt start-state adapter accepted this near-bound start and retained measured start as the first path point; no J4 zero or URDF-limit modification performed.
- Initial plan had 12.9 mm endpoint planning error and was not executed. Replanned with 2 mm position and tight orientation tolerances; exact saved path validated before motion. Plan: `logs/20261013_vertical_check_plan_precise.json`.
- Executed reviewed 42-point trajectory, 18 seconds movement plus 6 seconds hold, then post-result and stable-arrival checks. JTC success, stable FK requested-position error 2.51 mm, orientation tracking error 0.42 degrees. Encoder-derived tool-axis angle to base down 0.92 degrees. Logs: `logs/20261013_vertical_check_execution.json` and `logs/20261013_vertical_check_model_result.json`.
- Right arm now holds the first empty-gripper downward inspection pose; left arm not commanded to move. Physical vertical alignment remains unconfirmed pending operator front/side inspection. No grasp, camera-extrinsic change, or camera projection validation performed.

## 2026-10-13 - Second Vertical Inspection Pose

- Operator supplied two physical inspection photos: rear-to-front view shows residual tilt relative to cube column; right-to-left view appears approximately parallel. Photos are qualitative evidence, not a calibrated angle estimate or a uniquely identified joint offset. Do not apply a photo-derived compensation.
- After operator removed column, planned the same downward orientation at TCP [0.30, -0.27, 0.40] m. Reviewed 16-point saved path, endpoint planning error below 1 mm and modeled downward-axis error 0.38 degrees. Maximum endpoint joint change approximately 29.34 degrees.
- Executed exact reviewed path with 18 seconds movement plus 6 seconds hold and stable arrival checks; executor returned success, maximum endpoint joint error 0.20 degrees. Logs: `logs/20261013_vertical_check_pose02_plan.json`, `logs/20261013_vertical_check_pose02_execution.json`, and `logs/20261013_vertical_check_pose02_model_result.json`.
- Right arm holds second inspection pose. Await matched rear/front and side physical photos; comparison can help distinguish pose-dependent kinematic error from fixed base/tool alignment, but two qualitative views alone do not establish the root cause. No camera or zero changes during this inspection.

## 2026-10-13 - Read-Only J4 and Stock Tool Audit

- Operator reports base level; no base inclination correction applied. Both inspection photo sets show qualitative rear/front tilt and approximately vertical side view. No photo-derived angle or joint correction used.
- Local archived calibration identifies J4 negative stop as its zero reference, while generated stock URDF defines J4 axis [0,1,0] and range [0,140] degrees. J4 therefore needs a separately validated one-sided reference procedure, not wrist midpoint homing. Official 1.0 motor setup instructions require the arm initially near its calibration posture: https://docs.openarm.dev/1.0/software/setup/motor-config/ . This does not independently establish this unit's mechanical stop accuracy.
- Current stock hand mounting and hand-to-TCP transforms both have zero rotation; TCP translation is [0,0,0.067] m (marked CAD-derived temporary in local arguments). Driver reads motor positions directly; no joint-zero offset found in inspected read/write path. No residual custom-gripper angular correction found in inspected model transforms; physical mounting accuracy remains unverified.
- Offline hypothesis only: adding +4.16375 degrees to J4 for logged inspection states produces TCP shifts [1.35,16.21,10.46] and [-1.73,18.63,4.50] mm, with downward-axis errors 2.28 and 1.43 degrees respectively. This supports checking J4 but does not explain/identify all physical tilt. Report: `logs/20261013_j4_readonly_diagnosis.json`.
- No motion, controller switch, motor-zero write, or active-model change sent in this audit. Right arm remains in ROS position hold at second inspection pose. Next physical step requires clear workspace and controlled preparation for repeated J4 negative-reference measurement before any zero decision.

## 2026-10-13 - J4 Measurement-Only Flow and Preparation

- Operator confirmed workspace clear. Added `GuardedHoming.measure_lower_reference` restricted to J4/zero lower reference and stationary start within 10 degrees. It backs off, measures the negative reference twice, validates repeat/offset, and backs off again. Output is explicitly unverified for zero writing; no write-ready state is produced.
- CLI `--lower-reference-only --joints J4` permits diagnostic selection without enabling the general disabled J4 homing profile. Combining it with `--write-zero` is rejected. Focused tests: 24 passed, including diagnostic contact/backoff and unprepared-start rejection; CLI dry run and prohibited-write check passed.
- Added `config/j4_reference_preparation.yaml`. MoveIt planned a collision-checked 40-point return from the second inspection pose toward the hanging configuration, with J4 target 0.10 rad rather than the stop. Saved exact path validated and executed: 24 seconds movement, 6 seconds hold, post-result/stable check passed, maximum final joint error 0.33 degrees.
- Logs: `logs/20261013_j4_preparation_plan.json` and `logs/20261013_j4_preparation_execution.json`. Right arm remains in ROS hold at preparation pose. No J4 limit measurement or zero write yet; direct-CAN handoff awaits current operator support confirmation. J1-J3 and wrist zero values unchanged.

## 2026-10-13 - J4 Lower Reference Measured, No Zero Write

- Operator confirmed support for ROS-to-direct-CAN handoff. Session 010 stalled at initial backoff with wrist move gains. Added J4-specific move/search gains 60/1.5, preserving 5 deg/s, 2-degree command lead and 2.5 Nm feedback torque abort. J4 remains disabled for general midpoint calibration.
- Session 011 reached approximately -4.2 degrees but hit torque abort during contact confirmation; no result/write. Fixed seek to freeze the commanded target after suspected contact rather than continuing to build stop load during the confirmation interval. Regression tests including low-abort contact confirmation: 25 passed.
- Session 012 completed two repeated J4 negative-reference contacts; candidate encoder zero -0.07363431754 rad (approximately -4.219 degrees), repeat difference approximately 0.019 degrees. Measurement-only output explicitly has `zero_pose_verified=false`, `motor_zero_written=false`; write journal empty. Log: `logs/20261013_j4_reference_session012.json`.
- Program backed off approximately 3 degrees and remains holding. This establishes repeatable reference under configured mechanical-stop assumptions; it does not independently validate CAD hard-stop alignment or explain all photographed tilt. No J4 firmware write, camera extrinsic change, or visual grasp performed. Next step is a separately guarded zero-at-reference procedure if that correction is pursued, not pressing w on this measurement-only result.

## 2026-10-13 - J4 Reference Zero Written and Inspection Resumed

- Operator requested proceeding. Added explicit `--lower-reference-zero --write-zero` mode restricted to J4, excluding measurement-only; repeated reference measurement plus final-contact/stationary verification generates the write-ready result. General midpoint J4 profile remains disabled. Updated focused tests passed (25).
- Session 013 repeated contacts near -4.22 degrees and confirmed final contact at -0.07381551843 rad (-4.2293 degrees). Selected J4 disable/drift check, motor zero write and fresh near-zero feedback verification succeeded. No other motor zero written. Log: `logs/20261013_j4_zero_session013.json`.
- With operator supporting the arm, exited direct-CAN writer and restarted stock ROS bringup. All five controllers active; two-second right-arm feedback stable, J4 approximately -0.011 degrees. No software offset deployed. User then confirmed movement allowed.
- Replanned from fresh post-zero state to the original downward inspection target [0.25,-0.20,0.35] m; did not replay a pre-zero trajectory. Validated and executed saved 42-point plan with 18-second motion plus 6-second hold and independent stable arrival check. Executor success, endpoint joint error approximately 0.37 degrees. Logs: `logs/20261013_post_j4_vertical_plan.json`, `logs/20261013_post_j4_vertical_execution.json`, `logs/20261013_post_j4_vertical_model_result.json`.
- Right arm holds post-J4 inspection pose. Physical alignment improvement awaits matched operator photos; camera extrinsics and visual grasp still not validated. J1-J3 remain uncalibrated in this sequence.

## 2026-10-13 - Visual Grasp Calibration Data Audit

- Operator requested organizing existing evidence after persistent qualitative physical tilt. No new robot/camera commands or runtime parameter changes in this audit.
- Added offline replay/inventory script and report: `scripts/audit_grasp_calibration_data.py`, `logs/20261013_grasp_calibration_data_audit.json`, `docs/GRASP_CALIBRATION_DATA_AUDIT_20261013.md`. Recent D415 30+8 batches retain raw joints/RGB/depth, no missing image/depth files; original saved FK agrees with stock chain to approximately 5e-13. Distinct board mounts/setup batches are not pooled.
- Replayed old joints with recorded J4-J7 motor-zero convention changes, refitting only camera/board transforms on 30 training poses and testing 8 untouched historical poses. Heldout mean/max closure translation improved 9.225/15.187 to 7.727/12.927 mm. Seven remount pose leave-one-out mean/max improved 12.204/20.115 to 9.427/15.924 mm. These are closure residuals under rigid-mount assumptions, not physical grasp-center accuracy; no candidate deployed.
- Current runtime retains Oct 8 camera candidate, not independently validated after writes. Grasp config explicitly has unknown/unverified stock contact center. July custom-tool pivot estimate not accepted as current stock TCP.
- Identifiability clarified: unknown camera and board mounting cannot separate arbitrary J1/J7 zero offsets. Proposed minimal post-zero rigid-fixture pilot with heldout/return checks, then independent stock contact-center measurement and unseen-location grasp validation. Do not collect another large taped-board batch or continue photo-angle compensation without these controls.

## 2026-10-13 - Post-Zero Pilot First Six Poses

- Operator restarted power; no conflicting hardware writer present. CAN state-only check found both buses 8/8 motors, no fault status. Started right/can0 stock-gripper gravity compensation in interactive desktop terminal (h hold/u unlock). No new motor-zero writes.
- Operator reports board fixed. Created independent `raw_data/calibration/eye_to_hand/chest_d415_postzero_pilot_20261013` with generated robot model snapshot, SHA256 and J4-J7 zero-write provenance. No old-to-new remap applied to live post-zero states. Opened existing D415 collector with 1-second/0.2-degree save-settle gate and 12-sample pilot limit.
- Six operator captures retained: corner counts 24/24/24/24/16/19, per-image reprojection RMSE 0.225/0.301/0.392/0.353/0.581/0.356 px. Frames 5/6 are oblique or partly clipped; do not discard or relabel based on fit residual alone. Original images, depth, joints and board poses preserved.
- Requested return capture 4 was not an exact return: first-to-fourth FK displacement 74.25 mm/17.28 degrees. It cannot establish mount-slip absence or presence. First-to-fourth relative rotation magnitude discrepancy was 0.238 degrees; other pair discrepancies reached 2.629 degrees (3/4). These do not independently identify the fault.
- Six-pose fit kept all joint offsets fixed and estimated camera/board transforms only. Mean/max training closure translation 8.04/12.05 mm, rotation mean/max 2.17/4.79 degrees. Leave-one-out mean/max translation 17.30/29.14 mm, rotation mean/max 3.61/6.23 degrees. Limited pose excitation and unknown rigidity remain confounders; LOO is not a separately acquired grasp-validation test.
- Candidate camera differed from old camera by 24.90 mm/3.37 degrees; NOT deployed. Report: `six_pose_diagnostic.json` in pilot directory, with first/two/three/five/return quality artifacts. Runtime extrinsics and model unchanged, gravity program remains active. Next proposed check is repeated captures at one centered held pose without touching board, separating temporal instability from cross-pose inconsistency before collecting more diverse poses.

## 2026-10-13 - Static Pilot Repeat Group 7-9

- Operator saved three unmoved-board/held-arm repeats, all 24 corners detected. Reprojection RMSE 0.282/0.298/0.296 px; duration 18.38 seconds.
- Maximum pairwise camera board translation/rotation change 0.109 mm/0.0412 degrees; joint range at most 0.0219 degrees (J2), FK pose change at most 0.080 mm/0.0219 degrees. Static observation noise does not explain the larger cross-pose residuals, but neither mount motion during reorientation nor systematic vision/kinematic errors are excluded.
- Preserved `static_repeat_7_9_quality.json` alongside original raw samples in post-zero pilot directory. Samples 7-9 form one static-repeat group; do not treat them as three independent excited poses or independent heldout validation.
- No model, camera transform, robot zero or motion command changed. Next diagnostic requires clarifying board-to-gripper rigid attachment before claiming the unknown mount transform is constant across manually repositioned poses.

## 2026-10-13 - Local Grasp Calibration Code Audit

- Operator requested an alternative without further board-mount work, then read-only inspection of existing local calibration/grasp code. No hardware command or runtime compensation change in this audit.
- Reusable components: `src/alignment/pixel_tcp_calibration.py` fits local image/action Jacobian; saved JTC trajectory execution and arrival checks; YOLO/RGB-D detection. These do not by themselves constitute chest-camera closed-loop grasping.
- `scripts/calibrate_local_pixel_tcp_mapping.py` fits supplied samples only and writes config; its mode/dry-run flags do not implement acquisition or prevent the write. Do not run it as a no-write hardware calibration. `scripts/online_wrist_pixel_tcp_calibration.py` observes a fixed block through a wrist camera, so its measurement setup is not transferable directly to a fixed chest camera.
- `config/local_alignment.yaml` stores July wrist serial 236422071100 mapping; alignment explicitly disabled after old tracking problems. Do not reuse that mapping on D415 serial 035622061159 or treat historic disabled status as a new measurement of current controller performance.
- `scripts/calibrate_pointcloud_grasp_center.py` records a block center at an assumed known-good location, not an independent physical gripper contact center. `scripts/calibrate_template_center.py` summarizes detections through existing calibration. `scripts/check_grasp_center_alignment.py` consumes verified contact transform and model TF; it does not visually measure the real gripper. `scripts/calibrate_workspace.py` only enables the configured homography, it does not fit reference correspondences; current configured homography is identity/disabled.
- `scripts/visual_template_joint_target.py` maintains a template model orientation and verifies model TF, not physical closure. Missing pieces: actual gripper/contact feature observation, fixed-reference correspondence acquisition, depth/height-aware local mapping, independent heldout validation, and closed-loop execution consuming actual visual error.
- Important constraint: fixed chest-camera pixel coincidence at different depths is not physical XY alignment. Need depth/parallax-aware observation or calibration on the relevant fixed height plane; restrict initial local solution to known work area/pose/height and revalidate after changes.
- Ran existing grasp-center geometry and arrival tests: 13 passed. This is code-level verification only. Next implementation should add a chest-camera local grasp calibration/visual feedback path, not claim the old scripts are a complete ready-to-run solution or deploy a single universal offset.

## 2026-10-13 - Mounted Wrist D435 Initial FOV Check

- Operator installed wrist D435 and requested view-only inspection. Enumerated chest D415 035622061159 and D435 216322071123. Current D435 serial differs from the old wrist calibration serial 236422071100; do not automatically load its extrinsic or old local mapping.
- No ROS hardware/gravity writer was found in this check; chest pilot collector remained open. Captured aligned D435 640x480 RGB/depth without any robot command. Saved `logs/20261013_wrist_d435_fov_initial.png`, `_depth.npy`, and `.json` with actual intrinsics, depth scale and device serial.
- Initial scene has a cable crossing the image and a large near-gripper obstruction; no source cube visible. Overall valid depth fraction approximately 18.8 percent in this scene, not a target-depth quality assessment. FOV suitability for pregrasp/descent/attachment NOT confirmed.
- Opened live `scripts/view_realsense.py --serial 216322071123` in a desktop terminal. Requested cable routing and source-cube visibility inspection while arm stays still. Payload model, mounting transform, calibration and joint zeros unchanged; safe manipulation under the newly added load is not yet verified.

## 2026-10-13 - Right Wrist Payload Candidate

- Operator confirmed camera bracket follows the whole gripper, not finger opening, and requested payload update. Added `config/right_wrist_payload_candidate.yaml` and `scripts/prepare_wrist_payload_gravity_urdf.py` to generate an independent gravity-only candidate from immutable stock baseline. No active launcher/config replaced.
- Added estimated 0.120 kg payload to terminal `openarm_right_hand` because the gravity chain terminates there and excludes camera branches. Combined right-hand mass 0.542050906866 kg. Candidate payload center [0.100,0,-0.020] m in hand frame is an explicitly UNVERIFIED +X side-mount hypothesis, not a transform measured from the photo. Axis/mass/center/hardware validation flags remain false.
- Weighted combined COM [0.022995866,0.001291392,0.019857202] m; used parallel-axis point-mass aggregation for inertia. Candidate is not a full camera dynamics/collision model. Left link parameters, all joint transforms/TCP, zero settings and controller gains unchanged. Baseline not overwritten and repeated generation into existing output refused to avoid accidental double loading.
- Generated `generated/v10_bimanual_stock_d435_gravity_candidate.urdf`; provenance `logs/20261013_right_wrist_payload_candidate.json`. Eight focused stock/payload tests passed, covering source/left/kinematic preservation, invalid inputs and mass first moment/inertia. KDL added-gravity result matched numerical point-mass potential derivatives on three offline poses; report `logs/20261013_right_wrist_payload_gravity_check.json`.
- Candidate NOT deployed: side-axis sign and actual bracket COM still require confirmation before hardware use. No robot motion or control switching performed during generation/verification. Total mass basis: D435 nominal 75 g from official datasheet https://dev.realsenseai.com/download/42003/ plus provisional printed bracket/fasteners allowance.


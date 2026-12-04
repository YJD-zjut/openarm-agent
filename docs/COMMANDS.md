# OpenArm Skill Graph 命令手册

更新时间：2026-07-16

所有命令按用途分组。标记说明：

- `[SAFE]` 不动真机，只读、离线或 dry-run。
- `[CAMERA]` 打开相机/GUI，不动真机。
- `[ROBOT-READ]` 读取 `/joint_states`、TF 或 live-state，不发运动命令。
- `[ROBOT-MOVE]` 会向真机控制器发命令。
- `[EXCLUSIVE]` 独占 CAN/电机控制链，不能和另一条控制路径同时开。

## 1. 常用环境

主项目环境：

```bash
source "$HOME/miniforge3/etc/profile.d/conda.sh"
conda activate lerobot-py312
cd /home/yjd/openarm_skill_graph_demo
```

真机 ROS 环境：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
```

构建 OpenArm 工作区：

```bash
bash /home/yjd/openarm_ws/scripts/build_openarm_ws.sh
```

配置 CAN-FD，日常真机启动前使用：

```bash
bash /home/yjd/openarm_ws/scripts/configure_canfd.sh
```

电机初始化不是日常命令，会写电机配置/零位，只有明确需要时再跑：

```bash
bash /home/yjd/openarm_ws/scripts/init_motors.sh
```

## 2. Docker / FoundationPose 环境

检查 Docker：

```bash
docker run --rm hello-world
```

检查 GPU Docker：

```bash
docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi
```

配置 Docker daemon 代理：

```bash
bash scripts/configure_docker_proxy.sh
```

安装 FoundationPose Docker runtime：

```bash
bash scripts/install_foundationpose_docker_runtime.sh
```

FoundationPose 容器环境检查：

```bash
sg docker -c "docker run --rm --gpus all -v /tmp/FoundationPose:/workspace/FoundationPose -w /workspace/FoundationPose wenbowen123/foundationpose bash -lc 'source /opt/conda/etc/profile.d/conda.sh && conda activate my && python check_env.py'"
```

## 3. 真机 Bringup

### 3.1 双臂 forward position controller

用于 Joy-Con、forward position topic、轨迹录制/播放路径。

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
bash /home/yjd/openarm_ws/scripts/configure_canfd.sh
ros2 launch openarm_bringup openarm.bimanual.launch.py \
  arm_type:=v10 \
  use_fake_hardware:=false \
  robot_controller:=forward_position_controller \
  return_to_zero_on_activate:=false \
  right_can_interface:=can0 \
  left_can_interface:=can1 \
  left_hand:=true \
  right_hand:=true \
  launch_rviz:=true
```

### 3.2 双臂 joint trajectory controller

用于 MoveIt / FollowJointTrajectory 路径。

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
bash /home/yjd/openarm_ws/scripts/configure_canfd.sh
ros2 launch openarm_bringup openarm.bimanual.launch.py \
  arm_type:=v10 \
  use_fake_hardware:=false \
  robot_controller:=joint_trajectory_controller \
  return_to_zero_on_activate:=false \
  right_can_interface:=can0 \
  left_can_interface:=can1 \
  left_hand:=true \
  right_hand:=true \
  launch_rviz:=true
```

推荐真机装配/视觉抓取使用新版底层重力前馈 bringup：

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
  gravity_compensation_enabled:=false \
  gravity_compensation_scale:=1.0 \
  gravity_compensation_ramp_seconds:=2.0 \
  gravity_compensation_urdf_path:=/home/yjd/openarm_ws/generated/v10_bimanual.urdf
```

该重力前馈在 `openarm_hardware` 底层 `write()` 中叠加，不是旧的外部重力补偿示教程序，因此可以和 `joint_trajectory_controller` 同时使用。

### 3.2.1 左臂重力补偿 Leader bringup（右臂暂不跟随）

仅用于 leader 模式检查和后续 TCP 主从示教准备。它使用 bringup 内置重力补偿；启动前必须先退出独立的 `launch_grav_comp.sh` 重力补偿进程，不能让两个程序同时占用 CAN。该模式不启动左臂轨迹控制器，左臂使用实测位置保持与重力前馈；右臂仍是普通轨迹控制器，但本命令不会让它跟随左臂。

当前确认的接口映射：左臂 `can1`，右臂 `can0`。`return_to_zero_on_activate:=false` 禁止 bringup 将机械臂驱向零位。

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
bash /home/yjd/openarm_ws/scripts/configure_canfd.sh
ros2 launch openarm_bringup openarm.bimanual.launch.py \
  arm_type:=v10 \
  use_fake_hardware:=false \
  robot_controller:=joint_trajectory_controller \
  right_can_interface:=can0 \
  left_can_interface:=can1 \
  left_hand:=true \
  right_hand:=true \
  return_to_zero_on_activate:=false \
  gravity_compensation_enabled:=true \
  gravity_compensation_scale:=0.90 \
  gravity_compensation_ramp_seconds:=2.0 \
  gravity_compensation_urdf_path:=/home/yjd/openarm_ws/generated/v10_bimanual.urdf \
  left_measured_position_gravity_compensation_mode:=true
```

启动日志应显示左侧硬件接口 `CAN=can1`、`gravity_compensation=enabled`、`measured_position_gravity_compensation_mode=true`；spawner 不应启动 `left_joint_trajectory_controller`，而应启动右臂轨迹控制器。此阶段右臂不会跟随。主从采集启动前仍需单独验收右臂 TCP 跟踪精度。

### 3.2.2 TCP 主从跟随影子验证（不控制真机）

bringup 运行后，在新终端执行以下命令。程序订阅 `/joint_states`，通过 URDF FK
计算左右 TCP，并显示左臂动作映射到右臂后的目标与误差。默认只运行 SHADOW 模式，
不切换控制器、不发布轨迹，因此用于确认方向和比例，不会驱动右臂。

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh && \
  /usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/run_tcp_leader_follower.py
```

观察输出中的 `target_delta_mm`：左臂 TCP 沿 base `+X/+Z` 移动时右臂应同向，沿
base `+Y` 移动时右臂应反向（当前配置是关于 sagittal Y 平面的镜像）。影子模式目标
影子模式仅计算和显示映射目标，不会控制机械臂；请按 `Ctrl-C` 退出。
该步骤只验证映射计算，不证明右臂控制精度。此命令不带执行参数时始终是 SHADOW，
不会切控制器或发布轨迹。

如需启动真实跟随，先确认双臂周围及桌面上方运动空间无遮挡，操作者站在急停可及处，
且右臂起始姿态不会扫到左臂、桌面或相机线缆。使用下列命令启动“待机”跟随进程：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh && \
  /usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/run_tcp_leader_follower.py --execute --allow-execute
```

进程启动本身不会驱动手臂。按 `t` 开始跟随，再按 `t` 暂停并切回右臂普通轨迹控制器；按 `q`
退出。任一状态超时、低于 TCP 高度保护、关节限位或奇异位形都会停止跟随；不再限制
相对锚点的累计位移或转角。
关节只保留 URDF 硬边界前 `0.005 rad` 的数值保护，不再使用原来的 `0.04 rad` 大余量。
首次先确认右臂运动方向；若右臂方向异常，立即按 `t` 暂停，必要时按急停。本程序
仍使用经真机测试不理想的 Cartesian servo 原型，不用于抓取、接触或数据采集。

### 3.2.3 Local ATTACH Leader-Follower Teleop（XYZ）

此入口左臂作为重力补偿 Leader，右臂作为 Cartesian-servo Follower；当前只开放 XYZ，
右臂姿态固定。默认 dry-run 不创建右臂命令 publisher。真机模式通过 `--execute` 显式开启，
进程启动后仍处于待机，必须按 `S` 建立零点、再按 `SPACE` 才会开始跟随。真机模式检查
`right_joint_trajectory_controller` 与 `right_cartesian_servo_controller` 的状态，并向唯一 active
的右臂轨迹控制器发布短时关节轨迹；运行中不切换控制器。
开始前确认桌面和两臂周围无障碍、右臂处于高于桌面的自由空间、急停可触达，左臂重力补偿
bringup 已启动，右臂 `right_joint_trajectory_controller` 正常工作。

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh && \
  /usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/leader_follower_teleop.py \
  --dry-run --translation-only
```

按键：`S` 建立 episode 和左右 TCP 零点；`SPACE` 启用/冻结映射；`R` 冻结右目标并进入
clutch，再按 `R` 以当前左 TCP recenter 后继续；`F` 在 normal/fine 间无跳变切换；`E`
结束成功 episode；`X` 结束失败 episode；`Q`/`Esc` 停止。正常模式 1:1，fine 默认 0.4:1。
映射矩阵、deadband、单周期步长、workspace、相机和记录配置见
`config/teleop_leader_follower.yaml`。

状态行显示左臂相对位移、映射后的右臂 command 位移及右臂实际 TCP 与 command 的误差。
dry-run 时右臂不动，因此 actual-command error 会变大，这是预期现象。真机模式每周期目标
最多变化 2mm；越出当前宽松 workspace、实际 TCP 长时间超过 150mm 且误差持续不下降、状态超时、IK 奇异或关节限位
都会冻结 follower；当前 active 控制器保持不变。`Q` 会结束进程并发送保持轨迹。该真机执行链已经接入，
但尚未在本轮由 Codex 对实体机械臂执行验证；首次运行必须空手、在无遮挡自由空间进行，
按 `SPACE` 后先确认动作方向，异常立即再按 `SPACE` 冻结或使用急停。真机示教可加 `--record`；
dry-run 录制不能用于训练。

真机跟随命令（桌面终端运行；程序待机时右臂不会动）：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh && /usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/leader_follower_teleop.py --execute --translation-only
```

### 3.3 单臂排障 bringup

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
bash /home/yjd/openarm_ws/scripts/configure_canfd.sh
ros2 launch openarm_bringup openarm.launch.py \
  arm_type:=v10 \
  use_fake_hardware:=false \
  robot_controller:=joint_trajectory_controller \
  can_interface:=can0 \
  return_to_zero_on_activate:=false
```

### 3.4 Bringup 后检查

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
ros2 control list_controllers
ros2 topic echo /joint_states --once
```

如果已经启动 `openarm_bringup`，再接 MoveIt 用：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
ros2 launch openarm_bimanual_moveit_config moveit_existing_bringup.launch.py
```

不要在真机 bringup 上叠加 `demo.launch.py`。

## 4. 重力补偿

旧重力补偿示教程序是 `[EXCLUSIVE]` 路径。使用前确保没有 ROS bringup 或其他程序占用同一 CAN 口。

注意：这一节是外部重力补偿/示教程序，和 3.2 的底层内置 gravity feedforward 不是同一个东西。

右臂（原装夹爪，未安装腕部相机及支架）：

```bash
bash /home/yjd/openarm_skill_graph_demo/scripts/launch_stock_gripper_grav_comp.sh right_arm can0
```

此入口只为外部重力补偿生成右手 `0.422 kg` 聚合惯量模型。若重新安装腕部相机/支架，先重新核对负载模型，不要直接复用此入口。程序安全退出后电机可能仍保持使能；支撑住右臂后再关闭机器人电源。

左臂：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
bash /home/yjd/openarm_ws/src/openarm_teleop/script/launch_grav_comp.sh left_arm can1 v10
```

热键来自源码：

```text
p  print joints
r  save ready teaching point
a  save approach teaching point
g  save grasp teaching point
l  save lift teaching point
o  open gripper
c  close gripper
h  hold payload pose
u  unlock payload hold
s  save teaching points
q  save and enter idle
d  safe exit flow
k  hard disable flow
x  exit after idle
```

live-state 输出：

```bash
/tmp/openarm_right_arm_live_state.yaml
/tmp/openarm_left_arm_live_state.yaml
```

从 live-state 记录 teaching point，不打开 CAN：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/record_live_state_teaching_point.py \
  --name right_tcp_peg_calib \
  --arm-side right_arm
```

指定 state file：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/record_live_state_teaching_point.py \
  --name right_pre_insert_pose \
  --arm-side right_arm \
  --state-file /tmp/openarm_right_arm_live_state.yaml
```

## 5. 读取状态 / TF

读取当前关节：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/read_current_joint_state.py \
  --arm-side right
```

读取 TCP TF：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/read_tf_pose.py \
  --base-frame openarm_body_link0 \
  --target-link openarm_right_hand_tcp
```

调试 live joint/FK：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/debug_live_fk_pose.py \
  --base-frame openarm_body_link0 \
  --ee-frame openarm_right_hand \
  --samples 20
```

## 6. Joy-Con / 轨迹录制

Joy-Con RViz/forward position teleop，需要 forward position bringup：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
python3 /home/yjd/openarm_ws/scripts/openarm_joycon_rviz_teleop.py \
  --arm-side both \
  --orientation-debug
```

录制 forward position 轨迹：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
cd /home/yjd/openarm_ws
python3 src/openarm_teleop/script/record_joint_trajectory.py --output demo.json
```

播放 forward position 轨迹：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
cd /home/yjd/openarm_ws
python3 src/openarm_teleop/script/play_joint_trajectory.py --input demo.json
```

发送单个 forward position joint target：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_ws/src/openarm_teleop/script/send_joint_target.py \
  --arm-side right \
  --joints 0.0 0.0 0.0 0.0 0.0 0.0 0.0 \
  --publish-hz 50.0 \
  --move-duration 5.0 \
  --settle-time 1.0
```

## 7. 本项目 Skill Graph

Mock 运行：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python src/main.py \
  --instruction "把红色方块放进蓝色盒子" \
  --mock
```

Real dry-run，不动真机：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python src/main.py \
  --instruction "把红色方块放进蓝色盒子" \
  --real
```

真机执行必须显式 `--execute-real`：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python src/main.py \
  --demo_task pick_and_lift_red_block \
  --mode real \
  --execute-real \
  --stop-after move_to_object
```

从中间 skill 继续：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python src/main.py \
  --demo_task pick_and_lift_red_block \
  --mode real \
  --execute-real \
  --start-from lift_object \
  --stop-after lift_object
```

Stage 4 instruction dry-run：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/run_stage4_instruction_demo.py \
  --demo_task connect_red_to_blue_from_instruction \
  --mode real \
  --dry_run \
  --save_log false
```

双臂 Stage 4 dry-run：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/run_dual_arm_stage4_demo.py \
  --demo_task connect_red_to_blue_from_instruction \
  --mode real \
  --dry_run
```

## 8. Chest D435 相机

检查 RealSense 设备：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
python3 /home/yjd/openarm_ws/scripts/check_d435_chest_camera.py
```

指定 serial 检查：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
python3 /home/yjd/openarm_ws/scripts/check_d435_chest_camera.py \
  --serial 216322071123
```

发布 chest D435 ROS 话题：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
python3 /home/yjd/openarm_ws/scripts/publish_d435_chest_camera_ros.py \
  --serial 216322071123 \
  --width 640 \
  --height 480 \
  --fps 15
```

启动数据话题集合：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
bash /home/yjd/openarm_ws/scripts/start_openarm_data_topics.sh
```

停止数据话题集合：

```bash
bash /home/yjd/openarm_ws/scripts/stop_openarm_data_topics.sh
```

## 9. Eye-to-Hand 标定

当前 `config/eye_to_hand_calibration.yaml` 是 chest D435，不是 D415。

采集 eye-to-hand 样本：

```bash
cd /home/yjd/openarm_skill_graph_demo
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 scripts/collect_eye_to_hand_data.py \
  --arm right \
  --camera chest_d435 \
  --base-frame openarm_body_link0 \
  --ee-frame openarm_right_hand \
  --output /home/yjd/openarm_skill_graph_demo/raw_data/calibration/eye_to_hand/session_006 \
  --config /home/yjd/openarm_skill_graph_demo/config/eye_to_hand_calibration.yaml
```

采集时按键：

```text
s / Space  保存当前样本
r          撤销最后一个样本
q / Esc    退出
h          打印帮助
```

求解：

```bash
cd /home/yjd/openarm_skill_graph_demo
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 scripts/solve_eye_to_hand_calibration.py \
  --input /home/yjd/openarm_skill_graph_demo/raw_data/calibration/eye_to_hand/session_006 \
  --output /home/yjd/openarm_skill_graph_demo/config/eye_to_hand_calibration.yaml
```

验证：

```bash
cd /home/yjd/openarm_skill_graph_demo
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 scripts/validate_eye_to_hand_calibration.py \
  --calibration /home/yjd/openarm_skill_graph_demo/config/eye_to_hand_calibration.yaml \
  --config /home/yjd/openarm_skill_graph_demo/config/eye_to_hand_calibration.yaml \
  --camera chest_d435 \
  --base-frame openarm_body_link0 \
  --arm right
```

D415 已完成标定，当前文件：

```bash
/home/yjd/openarm_skill_graph_demo/config/eye_to_hand_calibration_d415.yaml
```

质量摘要：

```text
num_samples_used: 30
validation_error_m: 0.01616657869674493
mean_rotation_error_deg: 2.358790964728483
max_translation_error_m: 0.03326419950882054
max_rotation_error_deg: 4.474687022872256
```

如果需要重采 D415，仍然输出到这个 D415 文件，不要覆盖 chest D435 文件。

## 9.1 右腕 D435 Eye-In-Hand 标定

该流程用于求 `openarm_right_hand_tcp -> right_wrist_d435` 的固定外参。当前推荐流程是在底层 ROS bringup 已启动时采集，并使用 `--disable-live-state` 强制从 ROS TF / `/joint_states` 获取右臂姿态，避免误读旧的 `/tmp/openarm_right_arm_live_state.yaml`。

底层 bringup：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
ros2 launch openarm_bringup openarm.bimanual.launch.py \
  arm_type:=v10 \
  hardware_type:=real \
  left_can_interface:=can1 \
  right_can_interface:=can0 \
  left_hand:=true \
  right_hand:=true \
  return_to_zero_on_activate:=false \
  gravity_compensation_enabled:=false \
  gravity_compensation_scale:=1.0 \
  gravity_compensation_ramp_seconds:=2.0 \
  gravity_compensation_urdf_path:=/home/yjd/openarm_ws/generated/v10_bimanual.urdf
```

打开右腕采集窗口：

```bash
cd /home/yjd/openarm_skill_graph_demo
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 scripts/collect_eye_to_hand_data.py \
  --calibration-type eye_in_hand \
  --disable-live-state \
  --arm right \
  --camera right_wrist_d435 \
  --serial 236422071100 \
  --base-frame openarm_body_link0 \
  --ee-frame openarm_right_hand_tcp \
  --output /home/yjd/openarm_skill_graph_demo/raw_data/calibration/eye_in_hand/right_wrist_d435_session_005_ros \
  --config /home/yjd/openarm_skill_graph_demo/config/eye_to_hand_calibration.yaml \
  --num-samples 40 \
  --save-settle-sec 0.5 \
  --max-save-joint-drift-deg 0.15 \
  --log-file /tmp/right_wrist_eye_in_hand_collect_session_005_ros.log
```

求解：

```bash
cd /home/yjd/openarm_skill_graph_demo
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 scripts/solve_eye_in_hand_calibration.py \
  --input /home/yjd/openarm_skill_graph_demo/raw_data/calibration/eye_in_hand/right_wrist_d435_session_005_ros \
  --output /home/yjd/openarm_skill_graph_demo/config/calibration/right_wrist_d435_eye_in_hand.yaml
```

实时验证：

```bash
cd /home/yjd/openarm_skill_graph_demo
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 scripts/validate_eye_in_hand_calibration.py \
  --calibration /home/yjd/openarm_skill_graph_demo/config/calibration/right_wrist_d435_eye_in_hand.yaml \
  --serial 236422071100 \
  --arm right \
  --base-frame openarm_body_link0 \
  --ee-frame openarm_right_hand_tcp \
  --pose-source tf
```

2026-07-27 当前默认结果为 `session_005_ros_filtered20`：

```text
num_samples_used: 20 filtered samples from 40
validation_error_m: 0.01368
mean_rotation_error_deg: 2.96
max_translation_error_m: 0.02341
max_rotation_error_deg: 5.42
T_ee_camera_translation: [0.0877, -0.0364, -0.0833]
```

现场验证结论：多数姿态约 `20mm`，部分姿态会到 `30-40mm`。该结果可作为右腕近距离候选外参，用于腕部观察和 Local VLA 图像输入；不要把它作为最终毫米级 3D connector pose 的唯一来源。

## 10. 工作平面 / 像素到 Base

拟合工作平面：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/fit_workspace_plane.py
```

调试像素到 base：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/debug_pixel_to_base.py
```

## 11. YOLO / 数据集

采集 block YOLO 数据：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/capture_yolo_dataset.py \
  --camera 0 \
  --split train
```

当前数据标注只按 Label Studio 流程走，不需要考虑其他标注程序。

启动 Label Studio：

```bash
source "$HOME/miniforge3/etc/profile.d/conda.sh"
conda activate labelstudio-py310
label-studio start
```

浏览器打开：

```text
http://localhost:8080
```

标注后从 Label Studio 导出 YOLO 格式 zip，再导入本项目数据集。

导入 Label Studio YOLO export：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/import_label_studio_yolo_export.py \
  --zip /path/to/export.zip \
  --output-dir datasets/block_yolo/labels/train \
  --data-yaml datasets/block_yolo/data.yaml \
  --image-dir datasets/block_yolo/images/train
```

训练 YOLO：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/train_yolo_detector.py \
  --data datasets/block_yolo/data.yaml \
  --weights yolov8n.pt \
  --epochs 100 \
  --device 0
```

评估 YOLO：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/eval_yolo_detector.py \
  --weights models/yolo/block_detector.pt \
  --data datasets/block_yolo/data.yaml \
  --split val
```

实时 YOLO 检测：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/run_yolo_detector.py \
  --camera 0 \
  --required red_block blue_block
```

## 12. CAD / FoundationPose 6D Pose

生成 CAD 模型：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/generate_block_cad_model.py
```

用胸部 D415 采集 CAD pose 输入包，manual ROI。

注意：不要把长期需要复用的 FoundationPose 源码或采集包放在 `/tmp`；重启后会丢。当前固定路径：

```text
FoundationPose source: /home/yjd/openarm_external/FoundationPose
CAD pose packages:     /home/yjd/openarm_skill_graph_demo/results/cad_pose_input
```

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/prepare_cad_pose_input.py \
  --block red_block \
  --serial 035622061159 \
  --preview \
  --manual-roi \
  --intrinsics-config /home/yjd/openarm_skill_graph_demo/config/calibration/chest_d415_eye_to_hand.yaml \
  --output-dir /home/yjd/openarm_skill_graph_demo/results/cad_pose_input
```

窗口按键：

```text
r      框选 manual ROI
s      保存 package
q/Esc  退出
```

导出 FoundationPose scene：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/export_foundationpose_scene.py \
  --package-json /home/yjd/openarm_skill_graph_demo/results/cad_pose_input/<stamp>/package.json \
  --copy-mesh
```

运行 FoundationPose：

```bash
sg docker -c "docker run --rm --gpus all \
  -v /home/yjd/openarm_external/FoundationPose:/workspace/FoundationPose \
  -v /home/yjd/openarm_skill_graph_demo:/home/yjd/openarm_skill_graph_demo \
  -w /workspace/FoundationPose wenbowen123/foundationpose bash -lc 'source /opt/conda/etc/profile.d/conda.sh && conda activate my && python run_demo.py --mesh_file /home/yjd/openarm_skill_graph_demo/results/cad_pose_input/<stamp>/foundationpose_scene/lego_like_20mm_block_mesh.obj --test_scene_dir /home/yjd/openarm_skill_graph_demo/results/cad_pose_input/<stamp>/foundationpose_scene --debug_dir /home/yjd/openarm_skill_graph_demo/results/cad_pose_input/<stamp>/foundationpose_scene/debug --debug 0'"
```

导入 FoundationPose 结果：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/import_external_cad_pose_result.py \
  --package-json /home/yjd/openarm_skill_graph_demo/results/cad_pose_input/<stamp>/package.json \
  --external-result-txt /home/yjd/openarm_skill_graph_demo/results/cad_pose_input/<stamp>/foundationpose_scene/debug/ob_in_cam/000000.txt \
  --backend foundationpose_external \
  --output /home/yjd/openarm_skill_graph_demo/results/cad_pose_input/<stamp>/foundationpose_result_standardized.json
```

渲染 overlay：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/render_cad_pose_overlay.py \
  --package-json /home/yjd/openarm_skill_graph_demo/results/cad_pose_input/<stamp>/package.json \
  --pose-json /home/yjd/openarm_skill_graph_demo/results/cad_pose_input/<stamp>/foundationpose_result_standardized.json \
  --output /home/yjd/openarm_skill_graph_demo/results/cad_pose_input/<stamp>/foundationpose_overlay_minimal.png \
  --minimal
```

从 FoundationPose/CAD pose 输出抓取面 dry-run：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/plan_grasp_faces_from_cad_pose.py \
  --pose-json /home/yjd/openarm_skill_graph_demo/results/cad_pose_input/<stamp>/foundationpose_result_standardized.json \
  --block-id C \
  --arm right \
  --avoid-connectors bottom_hole \
  --top-k 5 \
  --output /home/yjd/openarm_skill_graph_demo/results/cad_pose_input/<stamp>/grasp_faces_C_right.json
```

重复运行 FoundationPose 检查稳定性：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/run_foundationpose_repeats.py \
  --scene-dir /tmp/openarm_cad_pose_input/<stamp>/foundationpose_scene \
  --repeats 3
```

## 13. 插接目标 / TCP / IK Dry-Run

从 blue block pose 选择 side hole 插接目标。

如果相机已经正确 eye-to-hand 标定，可用 base frame：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/compute_insertion_targets_from_foundationpose.py \
  --target-json /tmp/openarm_cad_pose_input/<blue_stamp>/foundationpose_result_standardized.json \
  --frame base \
  --eye-to-hand config/eye_to_hand_calibration.yaml \
  --calibration config/calibration.yaml \
  --output /tmp/openarm_cad_pose_input/<blue_stamp>/insertion_targets_dryrun.json
```

如果相机未标定，只能用 camera frame 做链路检查：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/compute_insertion_targets_from_foundationpose.py \
  --target-json /tmp/openarm_cad_pose_input/<blue_stamp>/foundationpose_result_standardized.json \
  --frame camera \
  --output /tmp/openarm_cad_pose_input/<blue_stamp>/insertion_targets_camera_only.json
```

读取 TCP pose 到文件：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/read_tf_pose.py \
  --base-frame openarm_body_link0 \
  --target-link openarm_right_hand_tcp \
  > /tmp/right_tcp_pose.json
```

由 red block pose + TCP pose 标定 `T_tcp_peg`，前提是 red pose 所用相机 eye-to-hand 正确：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/calibrate_tcp_to_peg_from_foundationpose.py \
  --red-pose-json /tmp/openarm_cad_pose_input/<red_stamp>/foundationpose_result_standardized.json \
  --tcp-pose-json /tmp/right_tcp_pose.json \
  --eye-to-hand config/eye_to_hand_calibration.yaml \
  --output /tmp/openarm_cad_pose_input/<red_stamp>/tcp_to_peg_calibration.json
```

从插接目标和 `T_tcp_peg` 计算 TCP targets：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/compute_tcp_targets_from_insertion_target.py \
  --insertion-target-json /tmp/openarm_cad_pose_input/<blue_stamp>/insertion_targets_dryrun.json \
  --tcp-to-peg-xyz X Y Z \
  --tcp-to-peg-rpy R P Y \
  --calibrated-tcp-to-peg \
  --output /tmp/openarm_cad_pose_input/<blue_stamp>/tcp_targets_dryrun.json
```

IK dry-run，不发送运动：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/ik_joint_target.py \
  --arm-side right \
  --x 0.30 \
  --y -0.05 \
  --z 0.45 \
  --orientation-mode preserve_current \
  --no-send \
  --output-json /tmp/pre_insert_ik_solution_dryrun.json
```

用前一个 IK 解作为 seed：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/ik_joint_target.py \
  --arm-side right \
  --x 0.28 \
  --y -0.03 \
  --z 0.45 \
  --orientation-mode preserve_current \
  --seed-json /tmp/pre_insert_ik_solution_dryrun.json \
  --no-send \
  --output-json /tmp/insert_ik_solution_dryrun.json
```

发送 FollowJointTrajectory joint target，会动真机：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/send_trajectory_joint_target.py \
  --arm-side right \
  --joints J1 J2 J3 J4 J5 J6 J7 \
  --duration 20.0 \
  --start-hold 2.0 \
  --post-hold 2.0 \
  --steps 1
```

## 14. 局部闭环拼接

打开局部相机窗口：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/run_local_assembly_window.py
```

局部窗口按键：

```text
1  选择 peg
2  选择 socket
鼠标左键  记录点
c  清除
s  保存图像和状态
y/f  人工标记成功/失败
q/Esc  退出
```

拟合局部像素到 TCP mapping：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/calibrate_local_pixel_tcp_mapping.py \
  --samples /path/to/samples.json \
  --output config/local_alignment.yaml
```

运行 guarded insert demo dry-run：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/run_guarded_insert_demo.py \
  --mode real \
  --dry-run \
  --source-preloaded \
  --target-preloaded
```

未完成有效 `pixel_tcp_mapping.valid: true` 前，`align_connectors` 不应真机移动。

## 15. 点云抓取

打开 pointcloud grasp GUI：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/live_pointcloud_grasp_gui.py
```

点云引导抓取 dry-run：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/run_pointcloud_guided_grasp.py \
  --block red_block \
  --dry-run
```

点云引导抓取真机执行：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/run_pointcloud_guided_grasp.py \
  --block red_block \
  --execute-real
```

记录最近一次 grasp trial 的操作员结果：

```bash
/home/yjd/miniforge3/envs/lerobot-py312/bin/python scripts/label_latest_grasp_trial.py \
  --success \
  --reason "grasp stable"
```

## 16. 夹爪

慢速夹爪动作，会动真机：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/slow_gripper_action.py \
  --arm-side right \
  --target-position 0.0300 \
  --max-effort 3.0 \
  --duration 4.0 \
  --steps 20 \
  --settle-time 0.03 \
  --no-stop-on-stall
```

## 17. MoveIt / Cartesian 小步

MoveIt Cartesian 垂直移动，默认不执行，只有加 `--execute` 才会动：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/move_tcp_vertical_cartesian.py \
  --arm-side right \
  --dz -0.01
```

执行：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/move_tcp_vertical_cartesian.py \
  --arm-side right \
  --dz -0.01 \
  --execute
```

TCP 小步 jog，默认不执行：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/jog_tcp_target.py \
  --arm-side right \
  --dx 0.001 \
  --frame base
```

插接坐标系 jog，只有 `--execute-real` 才动：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/scripts/jog_right_insertion_frame.py \
  --d1-mm 0.5 \
  --d2-mm 0.0 \
  --insert-mm 0.0
```

## 18. Cartesian Impedance 底层

新控制器与普通 JTC 并行工作：JTC 继续占用 `position`，阻抗控制器只占用
`effort`。阻抗控制器不会随 bringup 自动启动，项目配置默认 `enabled: false`。

编译：

```bash
cd /home/yjd/openarm_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select \
  openarm_cartesian_impedance_controller \
  openarm_bringup \
  --symlink-install
```

只读/plan-only，不加载阻抗控制器，不动真机：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
cd /home/yjd/openarm_skill_graph_demo
python3 scripts/run_cartesian_impedance_delta.py --arm-side right
```

隔离假硬件验证必须使用非默认 ROS domain：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
export ROS_DOMAIN_ID=99
ros2 launch openarm_bringup openarm.bimanual.launch.py \
  use_fake_hardware:=true \
  launch_rviz:=false \
  gravity_compensation_enabled:=false
```

假硬件执行入口：

```bash
cd /home/yjd/openarm_skill_graph_demo
python3 scripts/run_cartesian_impedance_delta.py \
  --arm-side right \
  --dx 0.001 \
  --execute \
  --allow-execute \
  --simulation
```

真机受控重启期间机械臂必须有可靠机械支撑。右臂 `0 mm` target 已于
2026-07-29 验证通过；复测命令为：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
cd /home/yjd/openarm_skill_graph_demo
python3 scripts/run_cartesian_impedance_delta.py \
  --arm-side right \
  --execute \
  --allow-execute \
  --zero-delta-validation \
  --output logs/cartesian_impedance_right_zero_delta_deadband_real.json
```

`--zero-delta-validation` 只接受严格零平移和零旋转，不能用于非零运动。
`config/cartesian_impedance.yaml` 保持 `enabled: false`。2026-07-29 的非零真机验收已
判定失败：不要重新启用或提高 wrench/effort；必须先解决驱动器侧方向相关死区、
量化响应和关节6负向跳变。

## 19. 一句话安全规则

1. 重力补偿和 ROS bringup 不同时开。
2. D415 未标定前，不拿 D415 的 pose 算真机 base/TCP 目标。
3. `demo.launch.py` 不叠加在真机 bringup 上。
4. 真机 bringup 显式 `return_to_zero_on_activate:=false`。
5. 没有 `--execute-real` / `--execute` 的脚本默认只应 dry-run；有这些参数才可能动真机。
6. 插接动作必须先完成 overlay、坐标链、`T_tcp_peg`、IK 和小步低速策略复核。
7. Cartesian impedance 真机执行前必须确认 JTC active、effort unclaimed、
   TCP/关节限位安全，并先完成 `0 mm` watchdog 测试。
## Leader-Follower execution backend

The current MIT hardware driver holds a position target even when a velocity
interface is claimed. Velocity-only forwarding is therefore disabled.
The right arm now uses `right_forward_position_controller`: differential IK
is integrated from the previous sent joint target, with speed, acceleration,
joint limits, feedback freshness, and command-to-feedback lead checks.
Stopping publication leaves a bounded position hold. Pause/exit holds the
measured position when feedback is fresh and restores the original JTC.
Resume reanchors at the held actual pose to discard old target backlog.

JTC remains responsible for grasping, transport, and pre-contact.

```bash
bash /home/yjd/openarm_skill_graph_demo/scripts/start_local_attach_teleop.sh --execute
```

Without `--execute`, this launcher defaults to dry-run. S starts an episode;
SPACE enables/freezes following; R engages/releases clutch; F changes scale;
E ends an episode; Q quits. Current mode is translation-only. The terminal
status fits on one line. No motion occurs at startup.

Near a joint boundary the position servo now solves bounded differential IK
with a 0.15 rad velocity-damping zone and acceleration limits, preserving the
0.02 rad joint margin. `LIMIT=J4` (or another joint) indicates proximity to a
boundary, not a pause. Unreachable outward motion is restricted; moving the
leader back towards a feasible target continues in the same TELEOP session.
Feedback loss, tracking lag, workspace escape and actual margin violations
still pause. These checks do not implement full robot/environment collision
checking, and a limit-constrained target is not guaranteed to be achievable.

Real teleop checks the configured CAN links before enabling and while running
(`leader: can1`, `follower: can0`, matching the current bringup). Carrier loss
blocks following even if joint_states continues publishing cached values.
This does not automatically reset CAN or validate freshness of each motor.
Q remains available during a link fault. Do not restart a failed bus with
pending driver commands; support the robot and resolve the fault before a
controlled restart and fresh-state verification.

`CATCHUP` means target progression is slowed by measured follower lag; the
session stays in TELEOP and resumes normal progression when feedback catches
up. The 20 mm TCP and 0.08 rad joint command-lead bounds remain in force.
Significant lag without measured progress for three seconds still pauses.
Every session writes `logs/teleop_feedback_*.jsonl` for tracking diagnosis.
Recorded action deltas use the sent joint command's FK, not the geometric goal;
both geometric goal and actual measured TCP are stored separately.

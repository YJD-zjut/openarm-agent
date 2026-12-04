# OpenArm Skill Graph 项目说明与当前进度

更新时间：2026-07-16

## 1. 项目定位

本项目目录：

```bash
/home/yjd/openarm_skill_graph_demo
```

真机 ROS 2 / CAN / MoveIt 工作区：

```bash
/home/yjd/openarm_ws
```

本项目的目标不是端到端 VLA，而是做一个面向积木装配的 Skill Graph 系统：

```text
语言 / VLM 指令
  -> Assembly Goal Graph
  -> Skill Graph 校验和展开
  -> executor 执行单个 skill
  -> evaluator 判断成功/失败
  -> 失败定位、重试或中止
```

VLM 只负责高层语义解析和 skill-level 判断，不直接输出底层机器人动作。真机动作仍走 `/home/yjd/openarm_ws` 中的 OpenArm ROS 2、控制器、MoveIt、CAN 和 teleop 脚本。

当前主任务对象是 20 mm 左右的红/蓝积木 block。近期路线已经从“桌面插接”切换到“双臂空中拼接 / CAD + RGB-D 6D pose 辅助插接”。

## 2. 环境边界

主项目 Python 环境：

```bash
conda activate lerobot-py312
cd /home/yjd/openarm_skill_graph_demo
```

常用于 perception、YOLO、FoundationPose 输入输出转换、离线计算、Skill Graph dry-run。

真机 ROS 环境：

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
```

常用于 bringup、MoveIt、`/joint_states`、TF、控制器、ROS Python 脚本。不要在同一个真机终端里混用 `conda activate lerobot-py312`。

## 3. 已实现能力

Stage 1/2 已完成基础 Skill Graph 框架：

- rule-based task parser
- skill graph planner / validator
- executor / evaluator 边界
- mock robot 和 real robot dry-run 路径
- run log 和 failure localization 基础结构

Stage 3 已完成单臂 scripted baseline：

- `ready` / `approach` / `grasp` / `lift` teaching point 驱动
- `--stop-after` 分段执行
- `--start-from` 从中间 skill 继续
- 真机执行必须显式 `--execute-real`

Stage 4 已完成双臂和局部装配骨架：

- `air_bimanual` 策略配置
- `grasp_target_block`
- `move_target_to_fixture`
- `move_source_to_pre_insert`
- `observe_connectors`
- `align_connectors`
- `guarded_insert`
- 局部相机窗口、人工点击、像素到 TCP 小步修正的安全占位

点云 / YOLO / 视觉相关已实现：

- YOLO block 数据采集、Label Studio 标注导入、训练、评估脚本
- connector keypoint / pose 数据采集、Label Studio/YOLO 格式导入、训练和评估脚本
- RealSense 点云抓取入口
- 工作平面拟合和像素到 base 调试

CAD / FoundationPose 路线已实现：

- 20 mm block CAD mesh / point cloud / metadata
- `RGB + depth + mask + intrinsics + mesh` 输入包导出
- FoundationPose demo scene 导出
- FoundationPose 结果导入为项目统一 `T_camera_block`
- CAD connector 投影 overlay 质检
- 从目标 block side hole 选择候选插接面
- 由 `T_tcp_peg` 把 peg target 转成 TCP target
- IK dry-run 和 seed 支持

## 4. 当前 FoundationPose 状态

Docker 已可用，FoundationPose 镜像和源码/权重已安装：

```text
Docker image: wenbowen123/foundationpose:latest
Source: /tmp/FoundationPose
Weights:
  /tmp/FoundationPose/weights/2023-10-28-18-33-37/model_best.pth
  /tmp/FoundationPose/weights/2024-01-11-20-02-45/model_best.pth
```

运行 FoundationPose 时必须用 `--debug 0`，避免 Qt/debug 可视化崩溃。

已验证过的样本：

- 桌面 red/blue block overlay 效果可用
- 多次 red block 重复采样平移稳定，但存在 180 度对称旋转歧义
- 手持 red block 用 D415 + manual ROI 可以得到合理 overlay

重要边界：

- FoundationPose 输出的是 `T_camera_block`
- 只有相机完成 eye-to-hand 标定后，才能把它转成 `T_base_block`
- 未标定相机的结果只能用于 overlay 和相机坐标系观察，不能直接生成真机目标

## 5. 相机和标定现状

当前有效 eye-to-hand 文件：

```bash
config/eye_to_hand_calibration.yaml
```

该文件明确属于胸部 D435：

```text
camera_name: chest_d435
camera_frame: d435_color_optical_frame
robot_base_frame: openarm_body_link0
ee_frame: openarm_right_hand
num_samples_used: 30
validation_error_m: 0.014344557300893322
```

局部 D415 当前 serial：

```text
035622061159
```

2026-07-16 已完成 D415 eye-to-hand 标定，输出文件：

```bash
config/eye_to_hand_calibration_d415.yaml
```

质量摘要：

```text
num_samples_used: 30
validation_error_m: 0.01616657869674493
mean_rotation_error_deg: 2.358790964728483
max_translation_error_m: 0.03326419950882054
max_rotation_error_deg: 4.474687022872256
```

因此：

- D415 可以用于近距离观察、小 block manual ROI、FoundationPose overlay。
- 使用 D415 的 FoundationPose 结果转 base/TCP 时，必须显式使用 `config/eye_to_hand_calibration_d415.yaml`。
- 不要把 D415 结果和 D435 的 `config/eye_to_hand_calibration.yaml` 混用。

## 6. 真机控制现状与红线

重力补偿和 ROS bringup 是两条互斥控制路径，不能同时抢同一条 CAN/电机控制链。

重力补偿用途：

- 手动拖动机械臂
- 读取实时关节 live-state
- 记录 teaching point
- 手持标定板采集 eye-to-hand 样本

重力补偿 live-state 文件：

```bash
/tmp/openarm_right_arm_live_state.yaml
/tmp/openarm_left_arm_live_state.yaml
```

ROS bringup / controller 用途：

- `/joint_states`
- TF
- forward position controller
- joint trajectory controller
- MoveIt planning / trajectory action
- 真机轨迹执行
- 受限 Cartesian impedance effort overlay（已通过 fake hardware，真机尚未启用）

真机 bringup 时必须显式设置：

```text
return_to_zero_on_activate:=false
```

不要在已有 real hardware bringup 上再启动：

```bash
ros2 launch openarm_bimanual_moveit_config demo.launch.py
```

如果已经启动 `openarm_bringup`，需要 MoveIt 时用：

```bash
ros2 launch openarm_bimanual_moveit_config moveit_existing_bringup.launch.py
```

当前毫米级底层状态：

- JTC/position servo 的真机响应存在方向相关死区和突跳，已拒绝用于 connector 最后几毫米。
- 新增 `openarm_cartesian_impedance_controller`，以 `J^T(K e - D xdot)` 生成受限 effort。
- 控制器具备 150 ms watchdog、wrench/关节力矩/slew 限幅、TCP 平移与旋转包络、
  最低高度和 URDF 关节限位检查。
- fake hardware 已验证 effort 生成、越界拒绝、watchdog 回零和退回 inactive。
- 真机右臂 `0 mm` target 已通过：TCP 位移 `0.069 mm`、峰值附加力矩
  `0.00634 Nm`、最终力矩为零、watchdog 已清除。
- 对静止关节速度的量化噪声增加 `0.05 rad/s` 死区后，零目标峰值力矩由
  `0.0704 Nm` 降低约 91%。
- 测试结束后阻抗控制器为 `inactive`，effort 接口全部释放，JTC 保持
  `active`，5 秒最大关节漂移 `0.022 deg`。
- 后续真机非零测试确认该方案不可用：`-X 0.5 mm` 在关节1峰值
  `0.471 Nm` 时只有 `0.087 mm` 正确方向运动，关节死区和量化响应主导控制分配。
- 高力矩测试曾触发已知的关节6负向离散跳动，因此已恢复保守参数、卸载实验控制器。
- 真机配置保持 `enabled: false`；当前底层状态为
  `cartesian_impedance_real_nonzero_rejected_joint_deadband_quantization`。

## 7. 当前插接路线判断

短期推荐路线：

1. 使用胸部 D435 做可转 base 的 FoundationPose / RGB-D pose。
2. 如果胸部 D435 看不到手持 block 或局部细节，再标定 D415。
3. 在 `T_tcp_peg` 未正确标定前，不执行由 FoundationPose 推导出的插接动作。
4. 先继续做 dry-run：overlay、候选孔选择、TCP target、IK 可达性。
5. 真机执行前必须完成：
   - 相机 eye-to-hand 对应正确
   - `T_tcp_peg` 由同步 live-state / TF + red block pose 标定
   - pre-insert / insert IK 结果复核
   - 小步、低速、可中止的执行策略

当前已知问题：

- YOLO 对“手里夹着的 block”识别不稳定，所以 CAD pose 输入支持 `--manual-roi`。
- 之前从 D415 结果算出的 `T_tcp_peg` 无效，因为当时误用了 D435 标定；现在必须用 `config/eye_to_hand_calibration_d415.yaml` 重算。
- 20 mm block 很小，单帧细节少，必须依赖 CAD、mask、depth 和 overlay 质检。
- side hole 有多个候选面，选择时要排除顶面 peg 和底面，优先 side hole，并检查高度和插接方向。

## 8. 旧路线保留情况

仍保留但不是当前主线：

- 桌面插接：容易碰桌、遮挡、推走 block。
- 纯 YOLO 2D 中心插接：不足以处理 6D 姿态和 tight tolerance。
- 局部像素闭环：代码骨架保留，但未完成有效 `pixel_tcp_mapping` 前不允许真机横向修正。
- ACT/VLA：可作为后续局部 `align_and_insert` skill，不适合作为当前全流程替代。

## 9. 下一步建议

当前最稳的下一步不是直接动机械臂，而是二选一：

1. 用 D415 重新采同步 FoundationPose + live-state 样本，标定新的 `T_tcp_peg`。
2. 用 `config/eye_to_hand_calibration_d415.yaml` 计算 blue block 的插接目标和 TCP dry-run。

在新的 `T_tcp_peg` 完成前，FoundationPose 结果仍只能用于视觉验证和离线链路检查，不能直接执行插接。

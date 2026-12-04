# Stage 3.6：当前观测到规划诊断的接线

本轮只修改独立 Adapter；不连接任务执行，不改变任何运动、接触、碰撞或停止规则。

## 状态来源与时间关联

`state_sidecar/joint_observer.py` 使用 ROS 系统 Python，仅订阅 `/joint_states`。
它不创建 Publisher、Service Client、Action Client，不启动驱动、不访问 CAN。
将最多 512 条右臂七轴和 finger_joint1 原始消息写入固定的
`/dev/shm/openarm_mcp_joint_observations.json`，原子替换，权限 0600。
缓存属于运行时观测，不是实验封存数据，也不是凭据。

启动方式（与现有 Bridge 同 Domain；本次为 0）：

```bash
source /opt/ros/humble/setup.bash
ROS_DOMAIN_ID=0 ROS_LOCALHOST_ONLY=0 /usr/bin/python3 \
  /home/yjd/openarm_skill_graph_demo/integrations/codex_openarm_mcp/state_sidecar/joint_observer.py
```

MCP 本身不启动该进程，也不能通过工具执行 shell。订阅器退出或缺少匹配消息时，
工具返回缺失原因，不能将最新/邻近消息填入历史 Snapshot。

启用 `--grasp-preview` 时，`StateEvidence` 在捕获 Snapshot 前完成绑定：
只有 ROS stamp 和七个关节数值完全一致，才附加夹爪测量。
FK 使用同一 Snapshot 的七轴数值和原封存 URDF、原 `SerialChainKinematics`。
输出标注 encoder FK，不是外部 TCP 测量；finger_joint1 是滑动关节值，不是内间距或力。
重复读取 Snapshot 不重新获取夹爪，也不重新计算成另一个时刻的状态。

## 标定与场景引用

`calibration_reference` 返回封存 URDF、手眼、共板相机链与历史场景的路径和 SHA256。
序列号必须对应实际 SDK 设备。`extrinsics_independently_verified`、
`current_mount_unchanged_verified`、`current_scene_verified` 均保持 false。
这是可追溯参考，不等于读取了当前生产 Planning Scene。

## 任务状态与原图谱

`get_available_skills` 可接收 `task_goal` 和 `target_assessment`：
`camera_name/revision/target_visible/reason`。判断必须绑定当前未过期 Snapshot，
同一 Snapshot 的判断不可被替换；校验提案时使用同一个 state_version。
这是 Codex 的视觉判断，不是独立测量，也不证明任何物理技能已完成。
仍调用原 `grasp_cycle_choices`，global 阶段不会因看到目标变成 local/prepared/aligned。
准备预览是诊断计算，不冒充图谱已批准执行 prepare_grasp。

## 双候选与隔离规划

`prepare_grasp_preview` 新增可选参数：

- `calibration_mode=historical_reference_diagnostic`：明确接受历史未核验外参作为实时观测的诊断假设。
  默认仍不隐式使用历史标定补齐实时数据。
- `support_region_1000`：同图像内可见桌面区域，与目标区域分开。
- `support_reason`：Codex 对方块平放支撑关系的视觉理由；不确定时省略。

复用原 `mask_surface` 的深度平面拟合，复用已批准的 `generate_support_candidate` 和
原 `grasp_candidates`；不重新实现抓取算法，不覆盖原位姿。
返回支撑证据、拟合残差、位姿变化和原始/约束候选。
实时预览仅返回候选摘要，完整矩阵保存在同一服务端预览中；
`check_grasp_plan` 返回选中候选的完整六维位姿，避免重复传输整批矩阵造成上下文膨胀。

隔离 worker 接受 `live_observation` 诊断输入：实际右七轴、同消息 finger1、同帧桌面平面。
保留原桌面尺寸和位置 XY，仅在 domain73 私有场景中使用观测平面；margin=0。
finger2 使用既有 URDF mimic，不冒充第二路测量。左臂无实测状态，历史左臂模型假设明确保留。
不修改生产场景、ACM、touch_links、阈值、附着规则、控制器或硬件。
同一候选的物体位姿、TCP 位姿和附着变换保持一致，约束候选不混用原始物体位姿。

实时检查继续使用原 30 秒 Snapshot 缓存期限，过期返回 `snapshot_expired`。
所有结果始终 `ready_for_execution=false`、`execution_authorized=false`。
即使三段通过，也只是上述假设下的规划诊断，不是真机抓取成功或运动许可。

实际验收与未通过项见 `acceptance/stage3_6_wiring/REPORT.md`。

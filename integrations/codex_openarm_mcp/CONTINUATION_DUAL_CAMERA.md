# 双相机与抓取后续执行接线（2026-12-02）

本次是接线开发和无运动验收。当前右臂仍保持在上次真实预抓取位置；没有下降、闭爪或抬升。本次新增一个必要的程序准备工具，完整配置发现14个工具。默认不使能物理执行。

## 双相机

`prepare_grasp_preview` 保留原单相机接口，增加 `camera_name="auto"`：

```json
{
  "snapshot_id": "实际快照ID",
  "object_id": "red_cube",
  "strategy": "auto",
  "camera_name": "auto",
  "bbox_1000": [500, 500, 780, 800],
  "camera_regions": {
    "d415": {"bbox_1000": [500, 500, 780, 800]},
    "d435": {"bbox_1000": [300, 200, 700, 800]}
  },
  "calibration_mode": "historical_reference_diagnostic"
}
```

上面ROI仅为Schema示例，不是当前目标坐标，必须由实际图像选择。根bbox字段保留兼容性；auto各相机实际使用自己的camera_regions。每路可以分别提供support_region_1000/support_reason；不能共享像素坐标。preferred_camera为可选语义偏好，只能选择通过原几何检查的相机。缺少某相机ROI会明确标未评估，不能伪装为看到了目标。

两路分别调用原 `planning.object_grasp.preview_object_grasp`，其中已有 `perception.sparse_cube_top.recover_top` 和原深度前景轮廓恢复。因此模型选物体ROI，不再必须猜精确顶面四角。原 `planning.object_grasp.camera_evidence` 根据可用性/原support_area_fraction或Agent明确偏好选择主几何，保留另一台的图像、几何、拒绝原因和坐标差异。主几何顶面还投影到另一台RGB图，供视觉交叉检查；投影不等于已匹配。

没有点云平均、未经验证的融合、新误差阈值、跨相机严格同步或标定精度提升。单台失败不使另一台失败；两台几何不一致会原样报告，不能凭规划更容易通过就宣称准确。

## 执行与准备

原 `execute_skill` 新增固定枚举 `visual_align`（最终接近）、`grasp`（闭爪）、`lift`。调用仍只有skill/bundle_id，不接受TCP、关节、速度、开度、文件路径或shell。原观察位与approach分支保留。

新增 `prepare_skill_execution(skill,parent_bundle_id,snapshot_id,assessment)`：

- 必须使用新鲜采集的实际图像进行Agent判断，并提供精确双相机revision与target_still_applicable/reason。快照原始时间戳不更新。
- 程序从当前父执行包的已准入候选恢复目标，核对当前原执行回执、驱动与保持参考；不把历史轨迹用于当前执行。
- visual_align：PassiveRuntimeReader读取当前反馈，原HardwareHooks.prepare检查实际绑定的名义与seeded走廊，生成程序包。execute时原ExistingFrozenCorrection再次读取状态并重新检查，调用原六维控制/被动guard/到位检查。
- grasp：复用原grasp_cycle_choices、grasp_admission、ExistingActuators.close和execute_agent_closure_once.py。assessment需要真实夹爪位置证据、grasp_ready、concrete_blockers以及原two_jaw_geometry_verified前置条件。缺少证据不能设真。原5分钟决策窗口、缓慢闭合/反馈保持/被动保护保持不变；contact_candidate不等于真实抓取成功。
- lift：目标来自原候选lift位姿，不由模型输出坐标。复用原24s配置的实际绑定六维检查/控制。携物场景必须参与检查。仅armed实验中，Agent给出明确视觉grasp_confirmed证据后，程序才调用现有SceneManager的WORLD→GRASP_CANDIDATE→ATTACHED事务并读回核对；未armed不能写场景。没有新增touch links或桌面豁免。附着是视觉条件下的规划模型，不能表述为测得夹持力或保留能力。后续碰撞拒绝不会删除已记录的附着事务。

工具准备不发送任何真机动作；其中armed lift准备可能修改PlanningScene，工具描述与注解明确标出。其他准备仅读取反馈、检查、保存程序文件。execute默认只校验；必须使用已授权的armed会话。未知/失败不自动重试；领取过的包不能重放。

阶段仅由原执行回执推进：approach→approached，visual_align到位→aligned，真实闭爪contact_candidate→closed，lift到位→lifted。模型判断不推进物理阶段。最终抓取成功仍需新的双相机RGB-D与实际反馈验证。

准备器产生的原程序证据按快照/回执绑定回SkillReader，随后可用原validate_skill_proposal/get_available_skills(proposal=...)校验同一个bundle；仅注册技能不代表当前可执行。

## 验收

- 最终全量自动化：288 passed，18.18s。新增测试包括Mock分派、包篡改、未知不重试、同ID附着/去重、无ACM改动、默认disarmed、实际stdio发现和回放输入拒绝。
- 封存真实RGB-D回放：双相机auto可保留D415有效几何、D435失败原因。不是实时任务成功率。
- 实际Codex只读验收第一轮：两相机真实图像/深度进入模型，auto选择D415；D435部分出画、平面内点不足，被独立拒绝。发现OpenArm Profile旧enabled_tools漏掉新准备器。
- 仅在OpenArm Profile备份后追加prepare_skill_execution白名单，不改变provider、模型、默认Plus或使能配置。
- 实际Codex第二轮：发现准备器→双相机判断→visual_align程序准备→原图谱accepted。原实际绑定走廊798检查通过，新包continuation_b51752756ef9461a900c2de717f7c0a7未执行。
- 两轮真实模型共9次MCP调用，execute_skill调用0次。原始事件/回复/工具结果/Token统计见acceptance/continuation_dual_camera_20261202/。
- 当前保持参考与原approach回执hash一致；213个src/原Agent文件与既有保护指纹一致；封存2841文件校验通过。

## 未验收

新visual_align、闭爪、抬升分支尚未执行真机验收；不得声称完整抓取链已成功。新接线的grasp/lift目前只有自动化/Mock覆盖。真实jaw-placement几何若不足，或携物碰撞检查拒绝，必须报告原因，不能伪造verified/grasp_confirmed或沿用旧桌面豁免。

后续限定实验使用当前新观测、新包和原保护执行链路；先验证最终接近，再根据动作后双相机证据决定闭爪，闭爪后重新观察决定是否具备携物抬升证据。现有记录中的预抓取成功不等于上述后续动作已完成。

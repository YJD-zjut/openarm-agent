# 两轮真实失败根因与状态职责

数据固定commit634d032。逐调用编号来自包内tool_calls/calls.json，审查派生为[evidence/TRACE_AUDIT.json](evidence/TRACE_AUDIT.json)。F=grasp/v241_grasp_20261210；S=grasp/v241_grasp_002_20261210。保留失败，后续成功不覆盖失败回执。

| 错误 | 真实记录 | 分类/源码 | 本轮处理 |
|---|---|---|---|
| permitted_face_pairs | F/S call3提交，call4取回invalid_arguments | 模型误命名+描述“permitted face_pairs”易误读；SkillPreparation.schema实际仅face_pairs | description给出精确JSON字段；不悄悄解释未知任务约束 |
| fresh_local_assessment_required | F/S call6 | 先只提交D415可见性，本地阶段期望D435。recovery.preparation_context验证当前视觉上下文；非物理不可达 | 不删除视觉判断；文档明确同帧get_available_skills目标评估，错误顶层透传 |
| preview_required | F/S call10 | approach尚无已生成preview；物理证据缺失且调用顺序复杂 | 不自动生成ROI或猜目标；具体错误不再淹没于generic failure |
| bbox_1000缺失 | F/S call11 | auto已含两个ROI，却全局required仍要求未使用顶层bbox；明确Schema/实现问题 | auto不再要求顶层bbox；单相机仍必需ROI；无相机坐标猜测 |
| 双相机支撑区冲突 | F call12/13、S call12 | 顶层support字段在Schema允许、dual()实际拒绝；工具契约不一致 | Schema条件表达原限制，说明支撑ROI必须各相机独立；不将共享像素映射到另一相机 |
| no_camera_with_usable_geometry | F call14、S call13 | 两相机blocker都是current_camera_extrinsics_missing；并不是两台深度相机损坏 | 原模式默认sealed_replay；续跑显式historical_reference_diagnostic才提供未验证历史变换；不自动提升标定真实性 |
| recovery_context_changed | S call18 | call14新snapshot、call15新preview，但未对该帧绑定视觉task context；call19补评估后可准备 | 父bundle不是视觉证据；不把旧判断套新图；具体错误透传 |
| invalid_attempt_id | S call17 | 轮询ID抄漏be（30字符），与提交32hex不一致；AttemptJobs.path拒绝 | 这是身份管理负担；自动身份提案待决，不改变幂等/重放语义 |
| opening_preparation_not_confirmed | F call20/25 | 开爪返回original_opening_unconfirmed/gripper_execution_unconfirmed；既有REPORT指出/right_gripper_controller/gripper_cmd未加载、后续只读查询确认 | 硬件接口不可用，不是模型或碰撞算法错误。本轮不启动服务，不伪造开爪成功 |

源码：[integrations/codex_openarm_mcp/src/openarm_mcp/skill_preparation.py:10](../../integrations/codex_openarm_mcp/src/openarm_mcp/skill_preparation.py#L10)；[integrations/codex_openarm_mcp/src/openarm_mcp/skill_preparation.py:54](../../integrations/codex_openarm_mcp/src/openarm_mcp/skill_preparation.py#L54)；[integrations/codex_openarm_mcp/src/openarm_mcp/recovery.py:5](../../integrations/codex_openarm_mcp/src/openarm_mcp/recovery.py#L5)；[integrations/codex_openarm_mcp/src/openarm_mcp/grasp_preview.py:54](../../integrations/codex_openarm_mcp/src/openarm_mcp/grasp_preview.py#L54)；[integrations/codex_openarm_mcp/src/openarm_mcp/grasp_preview.py:143](../../integrations/codex_openarm_mcp/src/openarm_mcp/grasp_preview.py#L143)；[integrations/codex_openarm_mcp/src/openarm_mcp/grasp_preview.py:276](../../integrations/codex_openarm_mcp/src/openarm_mcp/grasp_preview.py#L276)；[integrations/codex_openarm_mcp/src/openarm_mcp/attempt_jobs.py:15](../../integrations/codex_openarm_mcp/src/openarm_mcp/attempt_jobs.py#L15)；[integrations/codex_openarm_mcp/execution_worker/runner.py:134](../../integrations/codex_openarm_mcp/execution_worker/runner.py#L134)；[slow_gripper_action.py](../../scripts/slow_gripper_action.py#L129)。开爪服务缺失根因依据原REPORT与工具错误；本次导出的calls并未保存完整ROS发现输出，不能补造重启前服务列表。

## 连续入口错误被泛化

原server.prepare_stage只取body.failure_reason；AdapterError嵌套error.code被丢在preparation中，顶层一律current_evidence_review_required。现按failure_reason→error.code→原fallback传递failure_type，next_step沿用原message；完整preparation保留。不自动恢复/重试，不将参数错误视为需要重新采图。生产MCP入口测试证明拒绝不调用actuator，具体错误可直接读取。没有新回执协议。

## 状态字段应该谁管理

| 字段 | 当前管理 | 审查判断 |
|---|---|---|
| snapshot_id | 可省略→SnapshotStore.latest_id；不刷新 | 内部引用可推导；Agent必须仍可显式选择旧/多目标观测；新帧不能继承旧视觉真值 |
| revisions | RunContext按所选帧补齐 | 内部完整性字段；已有实现，不再次开发 |
| preview_id | candidate前缀唯一时推导；task scope无candidate仍显式传 | 可绑定当前目标的唯一preview，但多目标/多相机时必须保留Agent选择，作为待决改动 |
| parent_bundle_id | StageEvidence当前receipt可推导 | 内部证据身份；不得以模型声明替代，已有自动关联 |
| bundle_id | execute可用本进程最近同skill准备包 | 已有有限自动关联；claim和guard仍保留；unknown也消除默认引用 |
| attempt_id | Agent创建/抄回32hex | 纯工程执行身份；值得由Harness生成后返回；重试原请求如何识别须先定方案，不能省略即重发运动 |
| task_context | task_goal+当前相机视觉评估+真实stage_token | 混合语义。目标/策略/视觉判断属Agent；token/revision/receipt属程序。不得默认target_visible/grasp_ready为true |

## 失败与普通决策不能混为一谈

参数修正、未生成preview、缺少视觉评估、候选局部规划失败、硬件开爪接口丢失、未知执行状态应分别反馈。collision/unknown保留原证据和恢复语义，不能用新图像消除同一确定碰撞，也不能无视已消费bundle重播。预算耗尽不是全局不可达。本轮不改这些规则。

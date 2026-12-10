# RUA V2.5：实际Agent能力审查

日期2026-12-10。代码基线 `4c92825a5f078170a15d213d5201e4f424b2cbf8`，分支 `feature/embodiment-aware-grasp-v3`。只读审查+三个局部接口/错误反馈修改；没有机器人I/O，没有运动或控制参数修改。原提交和两轮原始证据保留。

数据基线：[RUA-experiments@634d032](https://github.com/YJD-zjut/RUA-experiments/tree/634d0325b47e59baa2eddf6d5d763b9f75de8d60)。以下“真机”只指该基线已有记录，本轮测试均为离线。

## 实际入口和工具

`bin/openarm-experiment --confirmed` 启动原生Codex，禁用shell_tool，显式列出15个MCP工具；`--bridge --skills --grasp-preview --skill-execution --arm-skill-execution`。没有 `--replay`，所以历史get_replay_observation在这次生产入口不可用。全组件注册表为16个，不能混同。模型GPT-6.2-Sol/low，CLI0.175.0来自实验配置，不修改默认Plus或认证。注册源码：[integrations/codex_openarm_mcp/src/openarm_mcp/server.py:85](../../integrations/codex_openarm_mcp/src/openarm_mcp/server.py#L85)；launcher：[源码](../../integrations/codex_openarm_mcp/bin/openarm-experiment)。

[TOOL_INVENTORY.json](TOOL_INVENTORY.json)通过真实server tools/list取得输入Schema/description/annotations；每项补充实际输出、前提、依赖、工程字段、重复/限制、抓取外范围和真机证据。使用无I/O stand-in，仅枚举；不是连接当前机器人验证。

| 所需能力 | 当前生产能力 | 范围和真实证据 |
|---|---|---|
| 主动不同相机观察 | 已实现 | 单/双RGB、深度、内参、缓存与新采集；不等于主动移动视角 |
| 本体状态 | 已实现 | Bridge关节、FK/夹爪enrichment；执行仍独立核验实时反馈 |
| 指定ROI空间几何 | 部分 | prepare_grasp_preview仅red_cube，含支撑面；非任意对象几何服务 |
| 机器人坐标变换 | 部分 | 程序内部相机→base/TCP；没有Agent可调用的通用transform工具 |
| 生成检查抓取/运动候选 | 部分 | 方块抓取task搜索/完整生产准备已真机；任意运动候选未暴露 |
| 指定末端绝对位姿 | 未实现为生产工具 | Schema不接收模型XYZ/四元数；旧脚本/模拟校验不能算可用 |
| 指定末端相对运动 | 部分 | 退让support_normal/reverse_approach为程序推导；没有通用delta接口 |
| 调整末端方向 | 部分 | 可选抓取策略/候选姿态；不可独立指定姿态操作 |
| 单独开闭夹爪 | 部分 | Approach内部开爪、grasp闭爪；没有通用独立open/release工具 |
| 局部视觉反馈调整 | 部分 | 新图像后审阅/重准备/退让；visual_align是候选最终接近，不是模型任意视觉servo |
| 成熟抓取/抬升 | 已实现 | 单技能+异步连续入口，四阶段受原准入；闭爪→Lift自动边有真机证据 |
| 失败原因/恢复 | 部分 | 原始错误、状态、候选coverage、退让；缺失action server不可由现有工具修复 |
| 实际物体状态验证 | 部分 | RGB-D、特征、模型视觉判定；FK/stall不证明物体成功；独立结果仍uncertain |
| 未预定义动作序列 | 受限 | 可观察/选择/恢复、组合已暴露技能；阶段/技能固定，放置/收纳/装配尚非生产能力 |

## 真正的生产调用链

Codex → server/RunContext → prepare_grasp_preview(模型ROI/策略) → execute_grasp_attempt → AttemptJobs持久身份 → StageEvidence.current → SkillPreparation.call → 固定runner --prepare → task_preparation/原生产候选准备 → 新bundle → SkillExecution.call → runner --execute/claim → opening/原受保护执行器 → post_motion_observation → review_transition → 证据充分继续，否则返回Codex。Grasp后实际状态绑定的Lift准备与候选携物场景独立执行，不直接重放名义Lift提示。

关键调用：[integrations/codex_openarm_mcp/src/openarm_mcp/run_context.py:6](../../integrations/codex_openarm_mcp/src/openarm_mcp/run_context.py#L6)；[integrations/codex_openarm_mcp/src/openarm_mcp/skill_preparation.py:46](../../integrations/codex_openarm_mcp/src/openarm_mcp/skill_preparation.py#L46)；[integrations/codex_openarm_mcp/src/openarm_mcp/continuous_attempt.py:17](../../integrations/codex_openarm_mcp/src/openarm_mcp/continuous_attempt.py#L17)；[integrations/codex_openarm_mcp/src/openarm_mcp/stage_evidence.py:22](../../integrations/codex_openarm_mcp/src/openarm_mcp/stage_evidence.py#L22)；[integrations/codex_openarm_mcp/src/openarm_mcp/continuation_review.py:84](../../integrations/codex_openarm_mcp/src/openarm_mcp/continuation_review.py#L84)；[integrations/codex_openarm_mcp/execution_worker/continuation.py:226](../../integrations/codex_openarm_mcp/execution_worker/continuation.py#L226)。

Skill Graph的真实生产源是external/openarm_agent/openarm_agent/skill_graph.py，经preload_graph校验导入位置，**不是**根config/skill_graph.yaml的抽象演示。旧GPTBackend未在此入口被用作第二个决策者。

## 实验结论边界

失败轮28工具/28用量事件，开爪接口未确认，Approach未完成。成功轮30工具/34用量事件，530.861秒包含外部续跑；四技能执行成功、Grasp→Lift自动；前两条边返回视觉审阅。操作者本次消息补充“物理抓取成功”，应独立标为事后操作者标注，不能改写原数据中的独立验证或将其记为无干预自主成功。

## 交付索引

- [失败根因](FAILURE_ROOT_CAUSE.md)
- [上下文审计](CONTEXT_AUDIT.md)
- [Skill Graph职责与限制](SKILL_GRAPH_REVIEW.md)
- [最小方案、待负责人决策和下一轮对照](V25_PROPOSAL.md)
- [逐调用、Token原始数值派生记录](evidence/TRACE_AUDIT.json)
- [测试结果](evidence/TEST_RESULTS.txt)

没有新框架、工具、配置项、速度/加速度/碰撞/通信阈值或人工审批。本轮没有宣称真机耗时或Token已下降。

## 执行Worker、反馈与粒度边界

SkillExecution.call只允许固定runner argv，并持有同进程锁；worker以mcp_execution_claim.json排他消费bundle，检查driver/reference/hash/current state。开爪失败没有Approach完成证据，不得仅因MoveIt候选曾准备成功而推进阶段。视觉对准与Lift由continuation.prepare_live读取实际反馈，更新候选携物场景，生成/核验reference并export_prepared；执行的ExistingFrozenCorrection可复用通过适用性核验的参考。本轮未改这些控制逻辑。

各技能仍启动独立prepare/execute worker并做反馈/场景采集，不是共享常驻控制上下文；本轮没有新增常驻服务或消除此开销。失败非零进程退出仍可能被SkillExecution概括为executor_process_failed，底层日志按需读；已返回JSON的具体失败证据由原receipt保留。不能宣称所有底层异常都已简洁透传。

AttemptJobs的后台任务仍属于MCP进程；240秒是单工具请求timeout，启动任务迅速返回+有界查询，不等于后台任务有独立进程生命周期。若MCP重启，owner_unavailable_no_replay/保留active lock会阻止重发，不能自行复活运动。控制驱动独立服务与MCP后台任务是两种生命周期。日志/receipt用于原有状态核验，不能让Agent用猜测恢复unknown。

生产固定15工具没有通用按文件路径read_log工具；相关诊断通过现有get_robot_snapshot(full)、技能结果、check_grasp_plan和外部开发只读审查获得。诊断能力与Agent能修复系统服务的权限必须区分。

代码位置：[SkillExecution.call](../../integrations/codex_openarm_mcp/src/openarm_mcp/skill_execution.py#L35)、[AttemptJobs](../../integrations/codex_openarm_mcp/src/openarm_mcp/attempt_jobs.py#L10)、[continuation.prepare_live](../../integrations/codex_openarm_mcp/execution_worker/continuation.py#L226)、[HardwareHooks](../../scripts/execute_moveit_then_pose6d.py)、[ExistingFrozenCorrection](../../src/task_runtime/subprocess_adapter.py)。

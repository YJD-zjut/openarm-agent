# OpenArm RUA V3.1 offline
开发接管时核对私有管理中心最新通知与[科研讨论区](https://github.com/YJD-zjut/RUA-experiments/blob/main/discussions/README.md)。监工按 WORKFLOW 在每轮服务器或真机实验后先归档完整证据并更新管理索引，再按日期、署名和所评版本追加固定报告链接、实测、失败、局限、独立分析与待评议问题。新主题更新首页，推送前检查并发，发布后回读。讨论不自动授权。

## New development session / 新开发会话接管 (2026-12-15)

开发会话中称呼用户为“东哥”。本机 Codex 的代号是“监工”。

| 成员 | 身份 | 职责 |
|---|---|---|
| 东哥 | 用户、项目负责人 | 科研方向、总体决策与团队协调 |
| 大G老师 | 网页版 GPT | 理论分析、学术讨论与独立评议 |
| 科学家 | 台式机 Codex | 算法研究、实验设计、开发与本地验证 |
| 监工 | 笔记本 Codex | 真机操作、服务器部署与实验执行 |

监工还负责结果归档，独立评估实验的合理性、可靠性和可行性，主动反馈问题。

先读 [科研管理中心](https://github.com/YJD-zjut/RUA-experiments/tree/main/management) 的 MASTER_ROADMAP → CURRENT_STATUS → RESEARCH_DASHBOARD → 对应 tracks，核对 WORKFLOW 与最新证据。开发会话再读 [会话交接](docs/SESSION_HANDOVER.md) → [真机手册](docs/REAL_ROBOT_RUNBOOK.md) → [实验交接](docs/EXPERIMENT_HANDOVER.md)。本真机分支聚焦 V3.1 真机稳定自主操作验证，暂缓新认知架构和学习模块。先查手册的启动阻塞，不假定能启动。手册不授权运动。不得编造或在硬件上试探未经核实的启动命令。

| 变更或问题 | 同一轮必须检查并更新 |
|---|---|
| 工作区、服务、模型、标定、启动入口 | [部署](docs/ENVIRONMENT_AND_DEPLOYMENT.md) 和真机手册 |
| 代码、工具、证据契约 | [工具](docs/TOOL_AND_EVIDENCE_CONTRACT.md) 和 [V3.1](docs/RUA_V31.md) |
| 实验、异常、可复用诊断 | 实验交接、私有证据索引及[排障](docs/TROUBLESHOOTING_AND_DATA.md) |
| 研究优先级、接管路径、批准边界 | 本页及会话交接，保留原批准范围及依据 |

按会话交接末尾的维护清单核验。历史按需查 [V3](docs/RUA_V3.md)、[归档](archive/README.md) 和 [README](README.md)。开发资料不得作为盲测任务提示。Use the native Codex Agent with guarded MCP. Keep GPTBackend, demos and graph paths out of production. No mandatory task template. Shadow grasp_geometry and support completion never authorize execution.

## Operating rules

Offline development does not authorize physical motion, activation, release, reset, service restart or collision-scene writes. For authorized runs confirm live feedback, retained reference, operator scope and emergency stop availability. Use guarded MCP only. Never issue raw joints, CAN, MIT or controller commands. Keep low-level control services independent of chat. No source or historical-log lookup during blinded tasks.

Use get_adapter_capabilities for robot knowledge and actual tool registration. inspect_scene is read-only and its shadow objects have no authority over MoveIt. Capture IDs, frames, timestamps, calibration and the distinction between measured and inferred data matter. Use the post-motion observation when sufficient. Obtain new data if stale or incomplete. A wrist image without paired joints cannot establish a base point. Hidden finger geometry is predicted only. Require actual closure evidence. No motion or stall alone proves object success.

Use get_operation_status for pending work. A new operation uses after_operation with the returned number. Never replay unknown, interrupted or consumed commands. Match execution identities and fresh evidence. A planning timeout leaves feasibility unresolved. Keep unconfirmed cancellation blocking parallel plans. Record actual partial motion and reconcile the retained reference. A camera change alone cannot resolve an unchanged collision. Candidate and release hypotheses persist until reconciled. Do not infer empty space from missing depth.

## Preserve controls and evidence
No unapproved gains/MIT/gravity/calibration/velocity/stop/collision-rule changes. Preserve existing current-state, collision and abnormal-stop checks. On interruption, record partial actual motion and reconcile exact measured holding reference before any new bundle. Passive monitor CAN_sends=0 does not imply no actuator motion. Never replay aborted bundles.

User approved 2026-12-08 position-window speed stop upper bound 0.20 rad/s (previous 0.18). This changes only that operating stop bound; the 0.10 s window, diagnostic review, reported/sustained-speed gates and other checks remain unchanged. New preparations must bind the updated artifacts; aborted or consumed bundles remain unusable.

The user previously approved candidate carry semantics, only cube/two opposing finger touch links, and bounded initial cube/table support-departure handling. Do not extend to hands/brackets/other objects or global ACM. Review exact current implementation before reuse; no widening as part of efficiency work.

User permanently approved 2026-12-08 an additional 0.10 mm penetration allowance for measured physical samples against the initial nominal cube/table support reference during lift. Only front_table/current_target_red_cube is eligible. The nominal departure must still never deepen and must clear the table without re-entry. The allowance is total relative to the initial reference, not cumulative per sample; other collisions and global ACM remain unchanged.

Keep baseline baselines/20261130_agent_grasp_lift_v1 immutable and preserve raw experiment data. Control processes must be independent services, not owned by a chat terminal. Archive detailed history rather than loading it all into runtime prompts. See docs/openarm_history/ for original AGENTS backups and acceptance reports for evidence; old status is not current hardware state.

Arrival acceptance defaults to original 3mm. The experiment launcher supports `--arrival-5mm-approved` only for an explicitly approved current trial; prior trial approval is not permission for new tasks. A single no-motion post-arrival recheck uses the same execution policy and preserves the failed original receipt. It never retries a motion or recovers a guard interruption.

Preclosure recovery: `prepare_skill_execution(skill="retreat_for_observation",retreat_mode="support_normal"|"reverse_approach")` supports confirmed approached/aligned state with measured open gripper. Old target applicability may be false/null; this never permits closure. A new same-snapshot preview can supply fresh target geometry. Otherwise raw visible-depth bounds plus known cube size form a conservative occupancy hypothesis; lack of a full pose is not ignored, and this envelope may block planning. Program derives movement from current FK and previous pregrasp clearance; no model coordinates/distance. Execute only a newly validated bundle. Actual successful retreat receipt opens local observation/reprepare, without claiming arrival at the taught observation pose. Reobserve and regenerate a new candidate; never continue the old closure target.

Closure evidence contract: the open RIGHT finger is normally invisible due to the wrist viewpoint. Invisibility ALONE is not a blocker and must not trigger retreat. Read compact Snapshot `decision_evidence.closure_geometry_review`: measured opening, paired encoder FK, BOTH nominal finger envelopes and conditional target comparison are retained even in detail=decision. Judge target applicability using BOTH cameras; then assess jaw geometry using the visible pad plus the measured/model-predicted hidden pad. `two_jaw_geometry_verified` means evidence-supported two-jaw placement, not simultaneous RGB visibility. Always label hidden pad predicted, not observed contact; missing measurements or concrete geometric conflict remains blocking. Do not automatically mark readiness true.

User approved 2026-12-03 measured trajectory-start joint deviation threshold .01rad (previous .003rad), checked per joint against the plan actual_start. This does not change retained command continuity, Cartesian arrival, limits, collision rules or stop checks. No old bundle becomes reusable.

## Action semantics

Independent execute_robot_action supports move_relative and gripper. Use metres and rotation vectors in radians about the actual TCP. Supply current holding_state and reason. close needs ready_to_close and concrete_blockers. Unmodelled payloads cannot use free-view motion. A free view does not imply arrival at a taught pose. Use prepare_skill_execution and execute_skill for selected guarded skills. execute_grasp_attempt is an optional composite. Its internal parent requirements never schedule unrelated actions. Review actual state before new runs. See docs/RUA_V3.md for limitations.

## V3.1 真机位姿运动默认约定（2026-12-12）
用户确认右臂常规位姿运动（观察位、Base/TCP 相对平移、旋转及组合）默认使用现有 MoveIt + 六维闭环补偿链路。执行层负责补偿，Agent 无须另发修正动作。按补偿后新反馈及原到位标准验收。单独夹爪操作不适用。补偿准备超时或中断保留部分运动证据，禁止自动重放。见 docs/TOOL_AND_EVIDENCE_CONTRACT.md。

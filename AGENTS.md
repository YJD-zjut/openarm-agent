## 2026-12-18 东哥明确的长期研发要求（核定58042285）
已核科研纲领、WORKFLOW、ISSUE_REGISTER及开放技术参考库。研究重要设计与实质瓶颈时主动阅读相关成熟开源源码、论文和官方文档，先查项目已有能力，合法复用优先，避免闭门造车和重复开发。报告区分第三方原有技术、本项目集成适配与原创贡献，注明来源/固定版本/采用部分/许可证及依赖/验证局限；参考库统一为~/evorua-management/research/OPEN_SOURCE_REFERENCES.md，稀疏未落盘时用git show固定提交读取，不误判不存在。
所有未解决问题在原权威台账记录唯一负责人（未认领写待认领及协调人）、延期原因、依赖条件、重新处理触发条件、验收标准及最近复查证据。阶段启动/收束、相关模块或能力/接口/模型/环境变化、同类反例或集成里程碑主动复查，原ID更新或重开；Resolved不等于Verified，不能按时限自动关闭。不得遗忘，也不要求遗留清零才继续研发；未知依赖如实标明，不虚构负责人已接收或验证结论，不增在线限制/审批。
当前仍按R03 §12.7 M-P1–P3在research/r03-monitor-prep推进，科学家独占当前物理执行/控制入口；两线结果分别固定、关键互审、逐步整合，不以本次规范更新扩展授权。

## 2026-12-18 成熟技术复用与遗留闭环
已读管理fa9070b5的WORKFLOW新增原则。遇实质工程难题先核本项目已有能力，再按需查成熟源码/官方依据，复用优先；参考库~/evorua-management/research/OPEN_SOURCE_REFERENCES.md，不另建平行台账。记录来源、许可、采用部分、适配与验证。跨阶段遗留按原ID记录负责人、依赖和复查触发，不因未知清零或全量审计阻塞无关研发；H10-LT/CR只对实际变动维护正负控，不增加Agent在线硬限制。

## R03 §12.7 接续（2026-12-18）
当前管理输入23f6a48，研究审查快照e538c1a；快照不冻结科学家正在演进的R03-C。监工认领M-P1原S新增独审、M-P2 E/A/B/C关键原件抽查、M-P3环境与H02/H04/H11独立研发准备。独立分支research/r03-monitor-prep，工作树~/evorua-r03-monitor。科学家维护执行/控制/Workspace/Duplex入口；监工不复制其路径候选、不修改其分支。后继正式分工与共同基线待双方实际交付协调。本轮不扩大服务器/训练/付费/真机/生产授权，未知保留，候选自测不代签独立采纳。

## R02 统一契约、双线并行、增量集成、交叉复核

依据管理中心 f63bce7 的 WORKFLOW 与 R02 §5。监工独立维护 research/r02-core，科学家唯一维护物理执行入口与隔离集成分支。以共同固定基线、Unified Contracts V0.2 语义和真实会话样例对齐，契约变更及时同步。两线分别验证最小成果后增量接线，记录 base/H/C/integration commit、环境、证据身份及未决。Core 经合法认知与行为接口使用经验。科学家复核 Core，监工复核 Harness，共同贡献如实注明。现有本地隔离授权、正式采纳边界及异步人类现实经验校验继续适用。

# OpenArm RUA V3.1 offline

## New development session / 新开发会话接管 (2026-12-12)

开发会话先读 [会话交接](docs/SESSION_HANDOVER.md) → [真机手册](docs/REAL_ROBOT_RUNBOOK.md) → [实验交接](docs/EXPERIMENT_HANDOVER.md)。当前只聚焦 V3.1 真机稳定自主操作验证，暂缓新认知架构和学习模块。先查手册的启动阻塞，不假定能启动。手册不授权运动。不得编造或在硬件上试探未经核实的启动命令。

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

## 科学家跨阶段遗留接续（2026-12-18 R03 §12 20b07341）
依据 YJD-zjut/RUA-experiments main 的 management/WORKFLOW.md、management/ISSUE_REGISTER.md 与 ENGINEERING_REGISTER.md。下文相对链接按该仓库 management/ 解析。
1. 发现与分级：记录真实证据、适用范围、影响、问题ID及责任人；先核当前实现，区分已证缺陷、能力缺口、待核风险和科研假设。安全/授权/执行未知、关键证据或评价失真只限制受影响路径或主张；其余合法工作照常。必要问题本轮定向处理，适合后续相关模块解决的随主线处理，暂不具备条件者显式Deferred。延期是有效决定，不是关闭。
2. 责任与条件：科学家和监工均可认领调查、修复、实验和跨阶段跟踪，按实际职责、环境、能力和依赖分配，不能默认科学家修全部、监工仅复核。同一问题唯一跟踪负责人（可有协作者）；同一物理写入入口、共享隔离集成分支各有唯一维护者。延期登记原因、所需依赖、重新评估触发条件、下次有意义的复查机会及验证标准；不能确定时标未知并说明。负责人变更须明确交接证据、版本及接收确认；未认领由顾问协调，不因等待协调阻塞无关开发。
3. 触发复查：阶段启动时查本阶段关联H/A模块的开放问题；相关能力、控制器、接口、模型、本体、感知条件或实验环境变化后，重要里程碑集成时，同类新反例/风险升级时，以及阶段收束时，按实际影响复查相关条目。复查确认依赖是否满足、是否仍存在及收益/风险，决定进入Planned/Investigating/In Progress、继续Deferred并更新触发条件，或证据支持Rejected/Superseded。无需每天全量复查、逐commit更新或无意义复跑。长期未触发但仍影响科研主线的条目在阶段评议中重新判断优先级。新阶段工单只引用相关ID和选中的任务，不复制问题状态。
4. 修复与关闭：先核已有修复和现行路径，复用最小复现/回归与已有证据；修复须记录固定commit、环境、实际验证、适用范围、反例、剩余缺口和复核身份。Resolved不等于Verified；L1普通修复可按原制度自测记录，L2按风险关键节点复核，L3重大正式采纳仍须独立复核、适用七维审查和东哥裁决。离线通过不冒称在线/接触/跨本体验证；未满足依据的部分保留开放。已关闭项出现适用条件变化或反例时恢复原ID复查，不改写旧证据。被取代的问题链接替代方案及依据，未知不补造。
5. 双主体集成：科学家和监工在各自分支自主处理认领事项，重要接口变化及时同步，必要时互相提供最小可用版本及原件；顾问在阶段启动、实质交付和收束时核对蓝图差距与相关遗留项，协调跨线依赖及责任归属。两端按实际参与范围交叉复核，不自审冒充独审。未具备条件的事项留在原台账，不为保持运行凑实验，不要求复核者在线才开展隔离候选研发。
6. 持久接续：科学家、监工下一次任务接续读取并将本条及统一问题入口同步至各自实际生效的角色AGENTS，报告路径、版本、回读；顾问同样执行。每次交付至少说明本轮相关新增/状态变化/延期/验证及下一触发条件，允许只引用既有权威记录。此为轻量长期维护，不要求重填全部历史问题；先对当前关键开放项补足，其他在相关变更时增量维护。
本条不改变最新本地隔离仿真自主授权、原始成绩与证据身份、独立保护或服务器/训练/付费/真机/共享生产授权；不自动下发R03-C，不关闭任何技术问题。与旧规则冲突时以最新自主研发授权及本条的非阻塞解释为准。
重要开放工程问题、能力缺口及技术债务在原权威记录中保留：稳定ID、现象/证据链接、适用版本/环境、当前状态、影响及风险、唯一跟踪负责人、关联模块/任务、下一步及验证/关闭依据。暂缓时额外明确：延期原因、待具备的条件或依赖、重新评估触发事件、最近复查日期/结果。确需等待人员或资源则明确；条件未知时记录下一次有意义的检查机会，不编造日期、依赖或结论。复核人按L1/L2/L3实际风险指定，跨线交接应明确接收方；负责人未确认时标待认领及协调人。
触发复查不等于立即修复或自动放行。条件成熟或影响升级时更新原ID状态、决定定向处理/继续延期/经证据否定或替代；已验证问题在相关版本变更、回归失败或新反例出现时可重开。Resolved只代表候选解决，Verified须满足本问题验证依据及适用审查，不覆盖历史；正式采纳另按L3。未证实的保护误拒、模型缺陷及科研假设不得登记为已确认Bug。
新阶段启动、相关能力/接口/环境变化、实质里程碑集成、同类反例和阶段收束时按关联条目轻量复查，非逐commit全表审计。台账不是第二TodoList、在线保护或新增审批；本轮实际任务仅在对应工单，问题状态以权威记录为准。

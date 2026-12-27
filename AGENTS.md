## R03-E 监工接续（2026-12-18，R03 §15 ba3919d5）
E-M01–05，独立分支 research/r03-e-monitor 从 b9240ff，~/evorua-r03-e-monitor。优先多样易辨场景与评价、主动感知与专业委托、动态 Self/World 和跨本体、独立自主操作及关键交叉核验。科学家唯一维护 E-I00 共享入口，尽早固定版本交增量集成。沿双蓝图、八项语义及原 DEBT-008/013、003、004 跟踪。试前登记，区分开发者、Agent 复合、自由组织、终答与物理效果，历史未知不重发，评价真值隔离。不重复追单一任务。仅独立隔离仿真与东哥已授权的现有服务器/模型，不动他人任务，不扩训练、付费、真机或生产，L3保留。

## R03-D 双线研发（2026-12-18，管理7bc78b9d §13）
监工正式认领D-M01–06，独立研发主体，主责主动感知、专业视觉/几何、Self/World、Panda/OpenArm语义适配及自己的隔离仿真实验；不能以只读复核或文档作为最终交付。独立分支research/r03-d-monitor，工作树~/evorua-r03-d-monitor，起点95bf843；监工既有输入ee94706及后续独立证据保留，实际共同基线由科学家D-I00增量集成记录，不回退祖先或盲覆盖AGENTS。
双线独立开发、统一八项语义契约、最小样例增量集成、双向关键交叉复核。科学家唯一维护共享集成/执行入口；监工可拥有自己的隔离仿真实例，不抢同一写入者。不复制已有运动规划和Workspace。跟踪DEBT-003/008/004沿原ID，明确负责人、延期原因、依赖、触发条件、验证标准，相关模块变化主动复查，不要求清零开工。重要技术先查原项目/共享OPEN_SOURCE_REFERENCES及成熟源码，记录许可与原创归属。
先实现实际能力、实验与证据，机制以观察积累为主，不设学习收益指标。可自主本地隔离仿真/原有本地模型；不扩展服务器、付费、训练、真机或生产授权。历史成绩、unknown隔离与独立保护不变。正式重大采纳仍按L3，候选自测不冒称独审。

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

## 开放学习与成熟技术优先复用（2026-12-18，东哥确认）

落实[科研纲领](https://github.com/YJD-zjut/RUA-experiments/blob/main/research/2026-12-16_EvoRUA_Research_Thesis_and_Methodology.md)同名长期原则。以既有[开放技术参考库](https://github.com/YJD-zjut/RUA-experiments/blob/main/research/OPEN_SOURCE_REFERENCES.md)为科学家、监工和顾问的共享技术知识库，不另建平行台账。
- 遇有实质工程难题、重要设计或拟引入算法时，先核本项目已有能力及历史证据，再按需阅读相关成熟开源源码、论文及官方文档；比较可复用模块、适配代价与真实能力边界。普通小修无需强制文献检索；不为查资料停下无关研发。
- 能合法复用则复用，能借鉴则适配，确有需求且适用方案不足才自主实现；记录关键来源/固定版本、实际采用部分、许可及依赖、适配差异、验证与未决。若使用自研方案，重大设计说明其相对于成熟基线的实际必要性，不强求创新或造新框架。外部演示、自报性能、源码可读性不等于适配已验或真实效果。
- 两位研发主体及顾问可按任务增量维护参考库，并共享有价值的实现、论文及反例；在现有工单/报告中引用相应条目，原作者及贡献归属可追溯。技术储备不是强制任务，重要进展或研发接续时增量复看，避免重复全量扫描和无意义追新。科学家、监工下次任务接续将原则和参考库入口同步到实际生效AGENTS并回读；顾问同样执行。
- 复用前核对适用的许可证、署名及依赖/模型/数据条款；按现有安全、评价及证据规范在合法环境中验证。隔离本地研发沿既有自主权，重大正式采纳按L3；不新增现场审批、运行时限制、服务器/付费/训练/真机或生产权限。技术参考不是降低安全、偷渡真值或剥夺Agent意图决定权的理由。

依据[固定工作流 580422851](https://github.com/YJD-zjut/RUA-experiments/blob/580422851d45a91adf4d8140fb4e79b17888182f/management/WORKFLOW.md)。[共享参考库及记录模板](https://github.com/YJD-zjut/RUA-experiments/blob/main/research/OPEN_SOURCE_REFERENCES.md) 维护线索、文档已读、源码已核、隔离复现、已验收适配等实际层级。区分第三方原贡献、EvoRUA 工程适配与原创科研，保留强基线与反例。历史阶段描述不替代当前工单，遗留问题仍按原 ID 与触发条件接续。

## R03-D 双线接续（管理 e0db05b0 §13，2026-12-18）

本地身份按设备持久指令，台式科学家 [Scientist]，笔记本监工 [Monitor]。科学家独管 research/r03-d-integration 与共享物理写入，双方在独立分支与独立隔离实例工作，八项语义契约对齐、增量合并、交叉复核。§12.7 和 R02 分工与路径均为历史，以下旧阶段文字不覆盖 §13。共享参考库与问题台账以 YJD-zjut/RUA-experiments 为准，本地缺文件可读取固定提交。沿用现有本地隔离授权、原件保护及 L3 采纳边界。监工独立贡献保留，未代签或覆盖其设备指令。

## R03-E 双线接续（2026-12-18，管理 ba3919d5 §15）
科学家认领 E-I00、E-S01–05，共同候选从 b9240ff9 接续，独管 research/r03-e-integration 及共享物理写入口；独立分支 research/r03-e-scientist。监工独立研发 E-M01–05。继承八项契约、双蓝图和原问题台账，按任务验证多种对象与实际位置、保持和搬放、程序与专业委托、认知成本及连续交互。分开记录真实自主、固定、提示、条件续行及未知。D轮工单与分支权限为历史，不改旧结果，不扩大训练、生产、付费、服务器或真机权限。L3正式采纳与交叉复核照旧。

## R03-F 双线接续 [Scientist][HC]（2026-12-18，04a86469 §17）
科学家认领 F-I00、F-S01–05，独管 research/r03-f-integration 和共享隔离物理写入；独立研发 research/r03-f-scientist。监工独立 F-M01–05。共同基线 c47d440。继承旧证据、原ID、保护、权限和交叉复核，L3采纳另审。E轮分支为历史。依据 https://github.com/YJD-zjut/RUA-experiments/blob/04a86469f132d90f4cc0b1947c55085f1230dbab/management/stages/R03.md#17-r03-f 及同版科研纲领。

### D049 八项物理交互科研共识（2026-12-18，东哥正式批准，长期有效）

1. **物理世界优先于形式化表达。** 数学、程序状态、数值指标是描述世界的工具；实际物理效果是检验结论的依据。
2. **承认物理交互中的不确定性。** 感知、测量、控制、材料形变、接触动态及仿真近似不可忽略；明确测量来源、适用范围、误差与未知，不以数值精确假装现实确定。
3. **连续物理过程不能由孤立数值定义。** 抓取、承载、释放、稳定与停止须结合时序、运动趋势、实际作用及后续效果；单点接触/法向/残差不是完整物理结论。危险瞬态仍须独立快速保护。
4. **接触是具身操作的组成部分。** 按操作意图、接触对象、方向、作用、力/速度、持续及真实风险区分必要、可容许与危险接触；不以纯避障定义操作，不以微小间隙或接触本身断言安全或失败，不普遍放宽保护。
5. **任务意图决定精度与评价。** 任务功能、真实安全和用户明确硬规格决定精度；事前定义功能及严格指标，分别记录物理效果、意图、数值、自主程度、安全及未知。历史评分保留，事后人类认可另列，不将多维结果强压为单一奖励。
6. **操作意图自主，数值实现专业委托。** Agent保留意图、行为组织和高层选择；专业模块负责合法规划、插值、跟踪、柔顺与局部闭环。区分原请求、接受目标、实际响应、残差、终止原因与未满足条件；不隐式扩大接触、释放或后继权限。
7. **认知与行为必须尊重真实物理时间。** 快速控制、中速感知及高层认知按真实需求协调，保持单写、合法干预及独立保护；明确事件、采样、发布、送达、候选、派发、实效及停稳，迟到不能追溯纠错。流式生成、运动重叠、取消回执不等于反馈利用、实际纠错或物理停稳。
8. **优先学习成熟实现，以真实证据推动修订。** 查真实源码、控制原理、适用本体、测量条件、版本许可及反例；合法复用、适配，确有必要才自研，不照搬阈值、不将外部性能等同我方实证。

八条是原第零条、物理事实与任务意图优先、专业委托及开放学习原则的深化，不是八个新机制。依据[D049](../discussions/D049.md)双方独立调研和顾问综合提案，东哥明确认可并要求长期纳入纲领。科学家与监工同步实际生效AGENTS并回读，顾问同样执行。具体技术取舍见D049及阶段工单；无新增在线审批，无自动生产采纳或训练资格。

## 当前收尾接续（R03 §23.6，管理21914b9）
科学家执行CLOSE-S1/S2和CLOSE-I，继承06b7f25/eddc965，独核监工42a3a6a。按原ID四类处置、修正资源账、最小原件去重交接，不另开阶段，不代签独立复核。切换Codex号先查后台回执，保留原安全和权限。

## R04 接续（管理319c6e1，management/stages/R04.md）
[Scientist][HC] R04-I00/03/04/05/07/08S 科学家认领。实际启动 2026-12-21 09:55:56 +08，管理319c6e1，共同109a9dc，research/r04-scientist和research/r04-integration。台式Panda隔离仿真，单写，沿既有协议和保护，无服务器、训练、真机和额外付费。先交共同语义与旧能力回归，再以实际运动期间可见的任务事件与不变/无关对照验证后继是否依据新证据改变，保留串行连续及暂停对照。原ID与未证范围按§5跟踪，记录反馈、实效及独立评价，不把仅时钟重叠视为认知纠正。监工请在原页交01/02/06字段与分支以便增量合入。

R04 监工设备专属启动参数与交接见 [监工原分支 AGENTS](https://github.com/YJD-zjut/openarm-agent/blob/29d3a10d2e2ab848f0833cdcbae86c3f74782019/AGENTS.md)。仅适用于监工，不改变台式机身份、权限或服务配置。

## R04-A 当前接续（管理5e4f9fdb，R04 §9）
[Scientist][HC] 科学家认领A-S01–05/A-I00，共同8d75532起，继续research/r04-scientist及research/r04-integration（唯一维护者），原R04为历史冻结。先修实际预派发反馈与合法后继，再以新ID验证Duplex/Workspace/专业运动和自主操作。监工独立A-M01–05，不代签、不改其专属部署。遵循双蓝图、成熟复用、原台账及本地隔离权限；不增训练/服务器直接操作/付费/真机权限。已证明未派发可以返回not_started，真实unknown仍隔离，不替模型补授权。

## 科学家当前阶段口径（2026-12-23，东哥重申）
当前优先搭好EvoRUA框架，用易辨对象、宽裕空间的简单任务验证通用接口、真实执行/反馈及连续任务衔接。复杂拥挤/避障、能力上限及核心机制收益延后。原困难场景/失败不改，不以复杂任务表现作为框架基础验收门槛，不据此无边界扩展模块。独立保护与真实物理评价保持。角色Scientist，按蓝图增量接续。

## R06 [Scientist][HC] · 2026-12-24
管理 780a047，唯一工单 management/stages/R06.md。R05/R05-B 限定收束。负责 S01–12、I00/01/02/04/06/07、监工线交核；research/r06-scientist → 唯一共同隔离 research/r06-integration，从 c9dfe5d7 继承。优先接通完整自主任务，保留串行、主动取证与合法不动、专业委托、真实反馈、分时钟与原件。推理取消不替代身体停止，未知不盲重放，不设默认次数预算。监工独管 OpenArm 物理写入和其服务器，不扩训练、付费、真机、共享生产。双蓝图与工程原 ID 接续，正式 Foundation 冻结和四机制启动另议。

## R07-A [Scientist][HC] 北京 2026-12-26
管理 5bb4fe3a、认领 da340941，management/stages/R07.md §1–7 取代 R06 停派。科学家 A01/02/04，71558f5c → research/r07-scientist 和共同 research/r07-integration；监工 A03。只读候选不授权，历史可读、当前适用、允许派发分离。单槽不假设并行解码，核实收、实际采用与净物效。原独立保护及未知隔离保留，不改变训练、外部服务、真机和生产授权。中报不停工，交本段后停止新派发，不自动开 B。

## R07-B [Scientist][HC] 北京 2026-12-27
按 4bcd272d §8、认领 d0494f2e 接续 B-S01、B-S02、B-I01。dc1e526c → research/r07b-scientist，独管共同隔离 research/r07b-integration。按触发交核监工旧及新增证据，原单写保护和权限不变，交评不自动采纳或启动 C。

## R07-C [Scientist][HC] 北京 2026-12-27
工单 management/stages/R07.md §9（20b4e94d，认领 6de0503d）。3a783e38 起，research/r07c-scientist 主 C-S01、C-I01，独管 research/r07c-integration，交核监工 711c73f2 后续 C-M01/02 并负责本端主模型接线。见到的区域不等于物体真值，读过不等于采用，重叠不等于收益。原保护、未知隔离、训练与外部服务等边界不变。B 停派不限制 C 隔离验证。首有效闭环/实质阻塞中报。

# OpenArm RUA V3.1 offline

## New development session / 新开发会话接管 (2026-12-12)

For a new **development** Codex session, first read [SESSION_HANDOVER](docs/SESSION_HANDOVER.md), [REAL_ROBOT_RUNBOOK](docs/REAL_ROBOT_RUNBOOK.md), and [EXPERIMENT_HANDOVER](docs/EXPERIMENT_HANDOVER.md). On demand consult [ENVIRONMENT_AND_DEPLOYMENT](docs/ENVIRONMENT_AND_DEPLOYMENT.md), [TOOL_AND_EVIDENCE_CONTRACT](docs/TOOL_AND_EVIDENCE_CONTRACT.md), and [TROUBLESHOOTING_AND_DATA](docs/TROUBLESHOOTING_AND_DATA.md). Current priority: stable autonomous real-robot manipulation and V3.1 regression; postpone architecture expansion and developmental learning. The runbook is not motion authorization; local CAN/service startup commands require verification, never invent or test unknown commands on hardware. Preserve existing controls and update handover pointers after material experiments. These development/review files are not task prompts: the armed robot-agent session follows the existing operating rules below and must not look up blinded task answers, source or historical logs.


Read docs/RUA_V31.md first on this branch. Shadow grasp_geometry and support completion never authorize execution. Preserve original receipts and distinguish empty closure from contact.

Read README.md, docs/RUA_V3.md and archive/README.md. The project root is /home/yjd/openarm_rua. Use the Codex native Agent with the MCP adapter. Keep prior GPTBackend, demo and graph paths out of production. The model selects information, action granularity, feedback review, recovery and termination. No mandatory task template. Do not inject experimental expectations into prompts.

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

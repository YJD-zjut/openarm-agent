# E1 interface recovery — minimal fix

Parent production: 4cfc0b327450e393beb946427f06b0b09b018cdb. Original failed experiment and data commit c887257193a5ee4747f053dbc69615affad77eb8 are unchanged. No motion, gripper command, driver restart, lock deletion or physical scene update was performed in this work.

## Execution identity

Actual calls 6–8 are preserved as a small request fixture. `server.call_tool_impl` previously created AttemptJobs before checking tool arguments; unknown `start_skill` reached the inner invalid_attempt_skill guard, leaving a finished/stopped operation. `start_or_get(after_operation=1)` returned that result, even after the Agent corrected skill.

Now both async action entry points validate against the SAME finalized tools/list schema before identity allocation, coroutine scheduling or active lock acquisition. Invalid requests return rejected / not_dispatched / motion_attempted=false and actionable field names; they create no operation number. After correcting a newly rejected request, submit normally without after_operation if no prior operation exists. No physical field is inferred.

For old persisted invalid_attempt_skill results only, a finished stopped operation with no motion, receipts or stage_result can obtain an explicitly requested successor. Its original identity/result is preserved. Every other stopped/unknown result retains the original blocking policy. Running/unknown ownership, partial-motion failure and duplicate successor requests remain non-replaying. Known ordinary preparation rejections already use needs_agent_decision/rejected and remain recoverable; no blanket stopped retry was introduced.

## What the model actually received

`HISTORICAL_MODEL_TOOL_VIEW.json` extracts only the two relevant declarations from the original session's response_item.additional_tools, with original session SHA256 and timestamp. Both were emitted as `args: unknown`. The description for prepare_skill_execution did NOT name candidate_carry_supported; that string was absent from the entire historical tools payload. Thus the structured production schema alone was not evidence of complete model visibility. The concrete runtime conversion dropped typed field access; its precise internal converter implementation is outside this repo.

`CURRENT_MCP_TOOLS.json` is from a REAL SDK stdio tools/list request to a fresh readonly MCP process, not a mock list. It includes the full assessment field and meaning for both entry points. The short tool descriptions now also explicitly carry skill and candidate-carry field names, so the information remains available even when the runtime renders args: unknown. No Harness/runtime replacement was made. A future native session must still validate actual behavior; offline tests do not establish new task success.

On invalid Lift fields, SkillPreparation validation returns the correct assessment.candidate_carry_supported name and meaning. The worker's original visual_grasp_confirmation_or_receipt_bound_candidate_carry_required rejection now returns assessment_field and next_step: assess current visual/model evidence and genuine contact_candidate receipt; supply true ONLY if supported. This is not grasp_confirmed. Existing geometry, attachment, support departure and collision checks remain unchanged.

## Continuous Grasp → Lift

No changes to continuation_review or continuous_attempt. Existing review_transition verifies current snapshot target/geometry, same genuine grasp receipt, measured gripper evidence and contact outcome; when supported it supplies candidate_carry_supported=true, grasp_confirmed=false to original Lift preparation. Existing production-entry regression test_attempt_mcp covers automatic progression and checks this exact final assessment. Historical real contact fixture regression also verifies the positive case and missing contact/occupancy/changed arm state negatives.

This E1 never used that transition: invalid entry skill stopped operation1; Agent then used separate prepare/execute. There is no evidence from this run that automatic transition code regressed. That does not prove every future observation will satisfy its conditions.

## Validation

- Actual call6 start_skill is rejected BEFORE any cursor/lock; no prepare or execute.
- Actual corrected call8 after_operation=1 enters the real MCP preparation callback against a restored OLD operation1; mock preparation records invocation, motion executor remains uncalled. Repeating successor returns operation2, no second prepare; old operation1 result unchanged.
- Unknown/partial/guard-stopped outcomes remain blocked. Existing request-response loss, restart and lock tests retained.
- Both advertised schemas and descriptions expose candidate_carry_supported.
- Missing candidate assessment returns actionable hint without default true. Correct assessment with no genuine grasp stage is rejected; wrong actual closure outcome is rejected; valid contact shape proceeds into original geometry admission and still rejects missing world geometry. No geometry is guessed.
- Existing production-entry automatic progression tests and real historical contact evidence fixture retained.

First full regression: 585 passed in 21.54s. Initial full attempt found only the closed import allowlist needed an explicit jsonschema allowance for server pre-dispatch validation; this dependency already exists in adapter validation, introduces no robot I/O or new package. Final targeted rerun after message/test assertion additions is recorded in TEST_RESULTS.json.

## Current physical state / experiment boundary

A fresh READONLY dual-camera snapshot and state were acquired under experiments/v25_interface_recovery_20261210/current_readonly_state. Both ROS cameras were paired to source stamp 1796889073340712438 ns; reported right slide 0.0260060536 m. D415 shows arm and cube at table; D435 shows cube next to the visible pad. This is not independent grasp confirmation or Lift success. No holding state was cleared or changed. Standalone Lift continuation requires operator on-site decision and NEW actual-state preparation; no historical bundle replay. Any continuation is a separate assisted validation, never a relabelled successful E1. A subsequent ordinary E1 requires its own trial ID and authorization.

## Scope

No calibration, camera selection, candidate generator, IK/MoveIt algorithm, controller, dynamics, gripper settings, ACM, collision tolerance or physical protections changed. No state machine, MCP tool, approval or AGENTS rule added. Runtime diagnostic images remain local; only sanitized request/schema excerpts and documentation are committed.

# V2.5 working calibration configuration fix

Parent: 486429516a09efe6ca935119293eabc3a58c547e. E1 baseline remains 3e17b3b and its failed session is preserved separately; this fix is not a pure V2.5-A comparison.

Root cause: grasp_preview defaulted to sealed_replay, rejecting RobotBridge images unless the Agent explicitly selected historical_reference_diagnostic. That made a robot configuration decision recur in ordinary tasks. The Agent also submitted approach before generating a preview; existing unique same-snapshot binding cannot synthesize a missing visual ROI.

Operator confirmed on 2026-12-10: “一直都在原位”, following the explicit unchanged-mount/approved-supervised-use question. This is installation confirmation and experimental use approval, NOT an independent accuracy measurement.

## Sources and transforms

`integrations/codex_openarm_mcp/working_calibration.json` pins the original four files by SHA256, scope and historical-use reference. Exact hashes matched the calibration_reference in archived successful `RUA-experiments/grasp/v241_grasp_002_20261210/tool_calls/calls.json` (one reference record, one exact match). No different extrinsics were introduced. `TRANSFORMS.json` contains the derived matrices.

- Model: sealed generated/v10_bimanual_stock_gravity.urdf; base openarm_body_link0, tip openarm_right_hand_tcp.
- D435 serial 216322071123: T_base_camera = FK(current paired snapshot seven joints) @ TransZ(-0.067 m) @ T_ee_camera from candidate_hand.yaml.
- D415 serial 035622061159: fixed base transform derived from common-board row0, recorded wrist joints, same FK and hand-eye chain. This is not re-estimated each task.
- Independent quantitative validation remains false; current verified-extrinsics flag remains false. Mount invariance is operator-reported. There is no new measured calibration accuracy claim.

## Behavior

An omitted calibration_mode on RobotBridge frames uses the pinned approved experimental configuration. Serial mismatch, missing/invalid configuration, source hash mismatch or withdrawn approval returns a specific blocker, never a substitute calibration. Both cameras retain separate transforms and per-camera target ROI. Explicit sealed_replay and historical_reference_diagnostic remain available. Replay remains unchanged. Existing paired joint/RGB-D and same-message gripper requirements remain.

Preview remains a geometric hypothesis, not execution clearance. Geometry validation, live scene preparation, collision checks, actual state binding, guarded execution and motion parameters are unchanged. Live results keep the existing compact candidate serialization; exact poses stay in the server's original preview store. Private diagnostic path recognizes this new artifact kind through the same existing live-check path.

No preview is auto-generated without Agent-selected ROI. Unique same-snapshot preview binding was already present and is retained; missing-preview feedback and tool description now identify the concrete prerequisite.

## Validation and experiment boundary

Tests use sealed real RGB-D with synthetic live metadata; they verify default approved loading, exact provenance, device mismatch, missing config, hash mismatch, separate dual-camera transforms, unchanged replay/diagnostic behavior and existing unique-preview/identity contracts. They are not new live calibration accuracy or motion validation.

No robot motion, gripper command, controller restart or experiment was performed for this fix. Original E1 failed session: rollout-2026-12-10T15-01-23-01a25ec1-b824-7fb2-92e5-665814a1386c.jsonl (local original; do not publish full session without sanitization). A new explicitly authorized trial must use a fresh MCP process from this commit and the ordinary task “抓起桌面上的红色方块，并将其抬离桌面。”, without calibration-mode or candidate hints. Preserve old trial as failure.

Final offline result: 573 passed in 23.71 s (entire adapter test directory; PYTEST_DISABLE_PLUGIN_AUTOLOAD=1, sourced /opt/ros/humble/setup.bash, project src + external/openarm_agent + adapter src on PYTHONPATH). Targeted three-file regression: 39 passed before the final cache-key update; full suite includes all of them. Early test invocations lacked ROS Python imports and failed collection/environment checks; corrected environment above passed without modifying those tests. Preview cache identity now includes the working configuration hash so an operator configuration change cannot reuse an old configuration's preview response.

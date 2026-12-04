# MoveIt → six-dimensional correction, 2026-11-29

One approved pose is now handled by `scripts/execute_moveit_then_pose6d.py`:

1. Validate the reviewed trajectory and exact six-dimensional goal file hashes.
2. Check current right-seven joint feedback and trajectory starting state.
3. Execute the saved MoveIt trajectory, retaining its timestamps and derivatives.
4. Require actual execution success and fresh robot/camera feedback.
5. Switch JTC → forward position controller while publishing its retained target.
6. Independently capture stable CAN feedback and exact retained command codes.
7. Generate an actual-anchored six-dimensional reference to the SAME goal.
8. Run the frozen six-dimensional outer loop with the existing passive guard.
9. Retain correction/filter/wire state; acquire new image and FK feedback.
10. Report actual goal error and return `observe_local` to the Agent.

No gripper, descent, lift, automatic rollback or motion retries are included.
The Agent calls this combined entry for an approved approach instead of calling
`execute_reviewed_pregrasp_moveit.py` directly and manually starting a second runner.
This is a reusable execution entry; existing Mock Agent dispatch is not retroactively
claimed to be a fully integrated autonomous hardware task.

## Files

- `src/execution/moveit_pose6d.py`: dependency-injected orchestration and stage admission.
- `scripts/execute_moveit_then_pose6d.py`: existing MoveIt/ROS/CAN/6D adapters.
- `scripts/handoff_retained_jtc_to_forward.py`: original handoff, now accepts `--output`.
- `config/moveit_pose6d_frozen.yaml`: successful run's unchanged control settings,
  without historical joint/pose/log bindings.
- `tests/test_moveit_pose6d_chain.py`, `tests/test_moveit_pose6d_adapter.py`.

## Input contract

`--plan` is a native saved MoveIt JSON (`planning_only: true`, `error_code: 1`).
`--goal` contains `key_tcp_poses.pregrasp`, a rigid 4×4 base-to-TCP transform.
`--goal-key` permits another explicitly reviewed key.
`--review` must contain:

```json
{
  "request_id": "unique-request-id",
  "plan_sha256": "exact-file-hash",
  "goal_sha256": "exact-file-hash",
  "goal_key": "pregrasp",
  "target_revision": "observation-version-used-for-target",
  "trajectory_and_correction_authorized": true,
  "correction_corridor_reviewed": true
}
```

The review covers BOTH the trajectory and the possible actual-to-goal correction
corridor. Planning SUCCESS does not establish physical collision clearance.
No new review or authorization was generated for the contacted block target.

Without `--execute`, the entry only validates files and does not access hardware.
With `--execute`, ROS must be sourced and JTC must be exclusively active at entry.
A global request claim in `logs/moveit_pose6d_request_claims/` prevents duplicate
execution even if a retry uses another output directory. Unknown outcomes stop.
Any ancestral `collision_incident.json` blocks use of that target/plan.

Defaults: correction reference motion 8 s, followed by the existing hold; final
FK task acceptance 3 mm / 1 degree, configurable. These are result criteria,
not altered controller protection gates. Final imagery/FK must be newer than
correction completion. No claim of independent physical TCP accuracy is made.

## Verification

29 tests passed: complete automatic order, same-goal enforcement, failed trajectory,
stale feedback/image, guard failure, residual error, collision admission, request
idempotency across output directories, file review hashes, and historical successful
six-dimensional reference replay. Historical replay verifies first-command
continuity, endpoint translation/rotation, and removal of the generator's return leg.

No ROS services, CAN commands, control switching or real motion were run for this
implementation/test round. Hardware validation of this combined entry remains due.
The earlier physical contact remains a failed pregrasp trial, not erased by this change.
Contact detection and full tool/environment swept-volume verification are separate
remaining requirements; this software handoff does not resolve their uncertainty.

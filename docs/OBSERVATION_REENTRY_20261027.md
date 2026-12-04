# Observation Reentry Trial

## Scope

Operator approved one empty-air approach to the previous observation target.
No descent, gripper operation, 1 cm probe, gain or compensation change occurred.
Right driver PID9043 remains active retaining its last target; left hardware
remains unconfigured. This is not verified grasp readiness.

`scripts/prepare_observation_reentry_20261027.py` passively sampled actual and
command CAN states for five seconds, verified stable reference/feedback and
continuity with the preceding J6 trial, and rechecked the historical two-stage
route from both actual and command starts. All 484 model checks passed.
Left positions came from today's disabled-arm snapshot, not fresh continuous
left feedback. The world was empty in the model; camera/bracket geometry and
actual finger geometry were not independently verified. Model validity is not
physical clearance metrology.

Execution reused the retained Stage3 publisher via
`scripts/run_stage3_observation_restore_once.py`, with unchanged guards and
12-second/14-second motion segments. Start was the existing command, not a
reset to actual position. No automatic return was performed.

## Results

Evidence: `logs/observation_reentry_20261027/plan.json`, `preflight.json`,
`can.jsonl`, and `execution.json`.

The sender completed without a fault. This means execution/feedback guards
passed, not that the physical arm accurately reached the target.

| Quantity | Result |
| --- | --- |
| Actual minus target model TCP (mm) | [-23.603, +4.668, -31.353] |
| Model position error norm | 39.521 mm |
| Model orientation error | 6.409 degrees |
| Reference minus actual joint error (degrees) | [5.093, 2.841, 1.617, 3.432, 0.896, 1.443, -0.546] |
| Final five-second TCP coordinate span (mm) | [0.170, 0.141, 0.083] |

These positions/orientations are computed from encoders and software FK;
no independent physical TCP accuracy measurement was made.

An additional passive ten-second observation after publisher exit produced
13995 latest-state snapshots. Every joint's first-to-last change was zero at
encoder resolution; maximum per-joint span was one tick, 0.021857 degrees.
These snapshots reuse the latest sample for other joints and are not 13995
independent full-arm measurements. The raw additional interval was not saved;
its summary is in `logs/observation_reentry_20261027/post_exit_summary.json`.
This supports short-term stationary feedback, not indefinite holding safety.

## Decision

Normal-amplitude air movement and short-term reference holding work under
this configuration, but static task-space tracking error is substantial.
Do not label the observation as accurately restored or truly vertical from
this result. No automatic next-stage movement, descent or grasp is approved
by the software result. Keep the existing holding target; do not disable the
raised arm or reset it to actual feedback as an exit shortcut.

The next separately reviewed task test, if authorized, should assess the
direction, repeatability and stopping of a bounded 1 cm relative command,
while explicitly distinguishing command-relative motion from actual TCP
motion. This report does not establish fitness for visual servoing.

The model-only MoveIt process was stopped after checking; it emitted its
previously observed teardown segmentation fault. This was after all validity
requests completed and did not stop or switch the separate hardware process.

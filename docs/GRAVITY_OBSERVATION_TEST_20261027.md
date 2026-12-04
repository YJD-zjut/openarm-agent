# Gravity Candidate Observation Approach

## Scope

Operator approved observation-only air motion after the successful low-pose
hold. No descent, gripper operation, 1cm test, gain/integral/limit adjustment
or automatic return occurred. Right hardware remains active retaining the
observation target; left unconfigured and grippers excluded.

The existing planner gained an explicit --gravity-candidate mode, selecting
the new hold feedback as its start reference and a separate output directory.
It retained freshness, stable baseline and actual/command continuity gates.
The previous historical intermediate/observation targets and12/14second motion
durations were reused. Both actual and retained-command paths passed484 model
checks, including actual left-arm positions from the current-session disabled
snapshot. The left snapshot is not continuous live left feedback. The model
does not independently establish physical obstacle or bracket clearance.

Offline KDL gravity at all sampled path positions, scaled0.75, remained below
the candidate's existing limits. No gravity cap was enlarged. Execution reused
the original retained sender and existing trajectory monitor. Both segments
completed without a guard fault; completion is not accurate-arrival evidence.

## Results

Evidence: `logs/gravity_observation_reentry_20261027/` contains plan,
preflight, execution capture, numeric analysis and raw post-exit capture.

| Metric | Gravity candidate | Earlier pure-PD observation approach |
| --- | ---: | ---: |
| Model TCP position error norm | 12.071mm | 39.521mm |
| Model orientation error | 2.597deg | 6.409deg |
| Actual minus target X | -3.964mm | -23.603mm |
| Actual minus target Y | +1.745mm | +4.668mm |
| Actual minus target Z | -11.267mm | -31.353mm |

All these are encoder plus software-FK quantities, not independent physical
metrology or proof of actual vertical orientation. SDK, gains and observation
command target match, but physical initial states and CAN queue settings are
not identical between trials. This is not a strict single-variable proof of
gravity compensation causality; it is encouraging task-response evidence.

Final reference-minus-actual joint errors in degrees:
[+2.229,+1.268,-0.328,+1.770,+0.721,+1.421,-0.525].
J3 now has a small opposite-side static error; model gravity is not proven
exact, and this observation does not authorize a new offset or gain change.

The final five-second model TCP spans were[0.053,0.182,0.007]mm. An additional
passive10second post-publisher capture recorded all right motors in state1,
zero receiver-drop reports, joint first-to-last changes zero at encoder
resolution and per-joint range at most0.021857deg. Raw capture:
`post_exit_can.jsonl`; summary:`post_exit_summary.json`. State snapshots reuse
latest other-joint values; their count is not independent full-arm sample count.
Short-term quiet feedback does not establish long-term stationary behavior.

Peak encoded feedforward values in SDK units:
[5.024,1.596,2.619,3.275,0.178,0.120,0.642], below the existing configured
caps[6,6,3.5,3.5,2,1.5,1.5]. This is a command-field observation, not measured
shaft torque or proof of internal current headroom.

## Boundary

The candidate executed the normal air approach and held its endpoint over the
observed window. Its12mm static model error is not precise positioning and
does not approve automatic descent or grasping. Next, only after separate
approval, one X+10mm relative-command test can check incremental direction,
response amplitude, cross-axis change, timing and stopping with unchanged
settings. Do not reduce the static error by resetting the support target or
adding another compensation loop.

The model-only MoveIt process was stopped after checking and emitted the known
teardown segfault; the separate hardware process remains active and unchanged.

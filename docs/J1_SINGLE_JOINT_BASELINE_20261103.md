# J1 fixed-posture baseline preparation

Offline preparation only. No driver/MoveIt process was found running at the
initial check. Today's powered state, payload and initial posture are not yet
confirmed. Yesterday's overlay is not assumed active.

## Finite first round

Use the existing Stage 3 position-command transport and seven-axis CAN
recording/analysis, not the old JTC-only diagnosis entry point. First identify
the loaded library, encoded gains, gravity settings and actual payload after
an independently approved startup. Do not change gains for this baseline.

Select one clear-air fixed posture and screen its full J1-only swept path using
fresh actual and retained-reference states, limits, model collisions and gravity
caps. A nominal +3-degree reference change is a screening candidate: previous
task motions included roughly 2.9-5.9 degrees of J1 change. Those coupled-arm
paths do not establish clearance or support for a J1-only sweep. Reduce or
reject the candidate if the selected posture cannot safely support it; do not
blindly enlarge the command or reset the retained reference.

Capture at least 5 seconds of stable initial feedback. Send a smooth 4-second
positive ramp, independently hold/observe for 10 seconds, then report that
segment before approving the exact reverse ramp. Keep all six other joint
references invariant at the CAN-code level. Do not return automatically or
use final return success as evidence the positive endpoint was reached.
The 4-second duration is a proposal requiring review with the actual swept
path and velocity/acceleration bounds, not a hardware-validated setting.

Record actual and command joints, velocity, encoded Kp/Kd, command feedforward,
SDK feedback effort, enabled state and data gaps for all seven axes. Evaluate
initial error, reference increment, actual increment, entire-motion RMSE/max
error, onset time, overshoot, final error and residual drift. Check collateral
joint movement and model TCP trajectory. Feedback effort is not a calibrated
physical torque measurement; model FK does not verify physical kinematics.

An initial reference error can make a decreasing target retain positive
position error, so classify direction by measured error/effort as well as target
change. Reject missing/stale feedback, unexpected commands/gain changes,
overspeed, violated motion envelope or instability. Preserve load support;
stopping publication retains the last target and is not an instantaneous stop.
The operator previously reported an emergency stop with braking, but today's
scene and readiness require confirmation before any live test.

Stop after this forward/reverse baseline. Select at most one J1 Kp candidate
only after reviewing it; keep Kd and all other parameters fixed. Any gain
handover must occur at a supported reviewed low pose, never as a hot change
against an existing raised-pose error. Return to a task-level trajectory after
any demonstrated single-joint improvement before claiming grasp readiness.

Reuse: `scripts/analyze_whole_arm_trial.py`,
`scripts/analyze_whole_arm_sync.py`, and the sender's tested position-code
preservation. Existing sender motion modes are fixed task paths, not a
validated single-J1 execution mode. A later execution entry must explicitly
enforce six-reference invariance before it is used.

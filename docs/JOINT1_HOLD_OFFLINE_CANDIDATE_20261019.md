# Joint-1 holding candidate: offline only

## Scope

No hardware source, binary, controller parameter, model, zero offset or hand-eye
configuration was changed. Candidate code lives exclusively under `tests/` and
is not imported or compiled into the ROS workspace. Existing driver remains live.

## Candidate behavior

Keep torque while error is within the existing deadband. Require 0.5 seconds of
continuous eligible opposite-sign error before unloading accumulated integral
toward zero at the EXISTING per-joint slew limit. Never cross zero in that
unloading step. Normal integration may subsequently build opposite-sign torque.
Keep existing magnitude bounds, moving-target exclusion and invalid/stale input
freezing. Interrupted reversal confirmation restarts. This is only a proposed
algorithm, not a selected or validated controller.

## Offline results

With an artificial +1.2 Nm or -1.2 Nm initial joint-1 integral and constant
opposite error of 0.003 rad, old logic reaches zero in 33.34 seconds; candidate
reaches zero in 3.45 seconds including confirmation. Both directions pass
increment/magnitude bounds, zero-error retention, invalid/stale input and disable
checks. The times describe synthetic fixed-error inputs, NOT robot response.
Original hardware helper tests also passed earlier.

Build/run (no ROS or motor access):

```bash
g++ -std=c++17 -Wall -Wextra -Werror \
  -I /home/yjd/openarm_ws/src/openarm_ros2/openarm_hardware/include \
  tests/test_offline_integral_candidate.cpp \
  -o /tmp/openarm_offline_integral_candidate
/tmp/openarm_offline_integral_candidate
```

## Not established

Reducing stored integral can remove needed load support, even with bounded slew.
Error reversal does not prove torque is unnecessary: friction, model error,
gravity and motor PD all contribute. No identified plant, physical stability
proof, collision proof, or bumpless activation/rollback implementation exists.
Do not deploy this candidate merely because its unit tests pass.

## Next hardware boundary

First prepare a supported, obstacle-free holding test and synchronized actual,
reference, integral torque and independent motion observation. Establish an
unchanged-controller baseline. A future candidate rollout must preserve the
current support torque at activation, provide bounded rollback, and require
explicit support confirmation before any driver restart/controller switch.
Record maximum joint excursion and drift over a longer hold, not only the
controller result or a three-second arrival window. Reject a candidate with
worse drift or any unsupported descent. Keep grasp descent, gripper closure,
and Jacobian probing disabled until holding behavior is validated.

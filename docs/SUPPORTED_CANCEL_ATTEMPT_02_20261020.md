# Attempt02: constant goal accepted, entry reference changed, no cancellation

## Actual commands and termination

User approved continuation. Exactly one four-second right-arm constant goal
was sent, equal to the pre-existing JTC reference. Goal UUID:
`becb06e7-a1be-4542-9199-8d36a8bb3108`.
No gripper/left-arm command, cancellation, second trajectory, controller switch,
gain/limit/integral/geometry change or automatic retry was sent.

Raw evidence: `logs/20261020_supported_cancel_physical_02.jsonl`.
Both supported preflight and final preflight passed. At approximately41ms
after send, reference change triggered `Constant reference changed unexpectedly`.
The entry exited3 and did not reach the cancellation phase. The finite goal
continued under JTC after client exit; independent read-only result query for
that UUID returned status4/SUCCEEDED, error_code0, "Goal successfully reached!".
Driver log separately reports accepted goal at ROS1792485987.456 and success at
1792485991.469. Success is not evidence of actual arrival or cancellation.

## New observed entry behavior

At first changed reference sample, J2 reference shifted by+0.004959182 rad
from the sent constant point, exactly equal to its actual-minus-old-reference
gap. J4 shifted+0.001144427 rad. This occurred before any cancel request, not
because of cancellation or an abort. Read-only parameter query confirms
`open_loop_control=false`; `interpolate_from_desired_state` is not set in this
installed Humble version. No parameter was written.

This is consistent with closed-loop trajectory entry from measured state to
the first specified point at0.2s. Sending identical target points alone did
not preserve the controller reference at the start. It can transiently remove
the existing position-PD contribution, before the requested cancellation test
even begins. This is a concrete interface issue, not proof of the root cause
of historical J4 weak response.

## Read-only aftermath and evidence gap

`logs/20261020_supported_cancel_attempt02_after_readonly.json` contains fifteen
seconds of subsequent feedback. Reference again equals the old submitted
target; maximum per-joint span is one position code0.02185694deg. J2/J4 actual
positions remain unchanged over that observation, still0.28414/0.06557deg from
reference. Model TCP spans [0.3056,0.0708,0.0233]mm. There is no independent
physical motion measurement and no complete continuous trace spanning client
exit through subsequent observer startup. Do not certify a transient-free
four-second action from this separated aftermath trace.

## Narrow offline correction

`constant_reference_goal` now sets its first point at0s, second at4s, with
unchanged existing reference and zero velocities. No JTC parameter was changed.
The zero-time candidate was NOT physically retried in this batch.

Native test at `tests/native_jtc_entry/` links the actually installed
joint_trajectory_controller2.53.1 shared library. Without creating a ROS node
or opening CAN, it reproduces measured-state entry for0.2s-first-point and
constant requested-reference sampling for0s-first-point. It covers initial
velocities0 and+/-0.03rad/s and sample times0,1,10,100,200 and4000ms. CTest
passes under-Wall-Wextra-Werror. This tests the interpolation component, not
full controller activation/goal validation, motor receipt or physical safety.

137 Python tests pass in3.94s. The unchanged reference-change guard remains;
it was not relaxed to let the failed attempt continue. Original probe and saved
plan executor remain blocked. The historical absolute-IK plan's0.2s first
reference point must likewise NOT be described as proven load-continuous entry;
its docstring is corrected, but its blocked trajectory is not deployed/changed.

## Status

The first constant action has terminal SUCCEEDED and JTC retains its endpoint.
The driver remains active. Cancellation and ten-second post-cancel holding are
NOT validated. J4 under-response remains unresolved. A later explicitly approved
attempt must use fresh feedback and all existing supported-handoff safeguards;
do not automatically resume stage B, restoration,2mm trials or visual servo.

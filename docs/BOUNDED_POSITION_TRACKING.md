# Bounded Position Tracking

The right task arm can optionally add bounded residual torque to the existing
motor PD command and model gravity feedforward. Enable with
`right_position_integral_enabled:=true`; default is false. The left arm is
unchanged. `scripts/start_visual_grasp_bringup.sh` selects the tested stock
gripper gravity model, right joint1 gravity ceiling 8 Nm, scale 1, and this
position compensation. It refuses a duplicate hardware process and checks
CAN feedback before startup.

The correction uses reference-minus-measured joint position, not a Cartesian
offset or camera calibration change. Parameters currently reside in
`openarm_hardware/position_integral.hpp`:

| Joint | Integral Gain (Nm/rad/s) | Torque Limit (Nm) | Slew Limit (Nm/s) |
| --- | --- | --- | --- |
| 1 | 12 | 1.50 | 0.40 |
| 2 | 12 | 1.00 | 0.30 |
| 3 | 10 | 1.75 | 0.20 |
| 4 | 12 | 1.50 | 0.40 |
| 5 | 3 | 0.20 | 0.07 |
| 6 | 4 | 0.40 | 0.12 |
| 7 | 3 | 0.20 | 0.07 |

Errors below 0.0015 rad do not accumulate. Errors above 0.08 rad and target
speeds above 0.03 rad/s do not accumulate. The last correction persists
during movement; thus a direction reversal must be checked experimentally.
Invalid input, motor feedback older than 150 ms, or invalid loop periods
freeze the correction. This freezes the additional integral torque only:
it does not replace a complete hardware feedback-loss stop mechanism.

Controller mode changes, configure/activate command synchronization,
deactivation, effort mode, and measured-position leader mode clear the state.
The limits bound additional integral torque; they do not bound total motor
torque, which also contains gravity feedforward and motor PD response.

`/dynamic_joint_states` publishes each joint's `integral_torque`. Probe logs
save reference, feedback, measured effort, and additional torque separately.
Action success is insufficient: assess both intermediate plateaus and final
TCP errors. Pose errors based on FK are not independent physical metrology.

## Validation To Date

Offline C++ checks cover bounds, slew, disabling/reset, missing feedback,
invalid input/time step, no-error behavior, and a friction plant in both
directions. The latest focused Python regression suite passed 33 checks.

Joint6 same-target approach-direction difference at the low test posture:
before about 1.4425 degrees; with compensation about 0.0437 degrees.
Final FK TCP tracking error after the joint6 sequence: 0.847 mm.
Joint4 low-posture sequence returned with 1.877 mm FK TCP error. Intermediate
plateau median errors were +0.159, -0.172, -0.037 and +0.022 degrees.
Elevated whole-arm tests now pass the arrival gate at the tested poses.
Contact/attachment tasks and physical grasp-center accuracy are not yet
validated with this feature.

Revision 2 increases only joint3 residual ceiling to 1.75 Nm. In a
margin-safe hover, its prior 0.75 Nm ceiling left a 0.731-degree position
error (about 0.79 Nm of motor PD torque), implying about 1.54 Nm residual
demand. This change does not increase gravity ceilings or motor KP/KD.
The offline friction test now also covers joint3 demand above the old cap.

The revision-2 hover request was [0.30855, -0.15594, 0.44] m, with
0.04 rad orientation tolerance and joint-limit margins. Arrival error to
the requested position was 1.194 mm, with 0.167 degree rotation tracking
error. Joint3 additional torque peaked at 1.450 Nm. Settling took about
23 seconds beyond the initial 12-second post-result recording period;
this is not a validation of fast servo tracking.

All 1599 samples in the following 25-second hold met the 3 mm / 2 degree
gate: maximum tracking error 2.487 mm, requested-position error 2.369 mm,
and rotation tracking error 0.568 degree. Final tracking error was 0.891 mm.
Joint3 still moved 0.262 degree and maximum TCP displacement from the first
sample was 3.603 mm. Thus bounded arrival passed, but zero drift was not
demonstrated.

The original strict 0.50 m hover failed and put joint5 at its model limit.
It was not forced through that limit. The successful test changed height,
orientation tolerance and IK solution; it is not a same-pose, cap-only
comparison. Raw results are in logs/20261012_integral_v2_hover44_execution.json
and logs/20261012_integral_v2_hover44_long_hold.json.

Cartesian goal planning adds a 0.10 rad goal margin for joints 1,2,3,5,6,7,
checks the returned endpoint and saves those bounds in the plan. The saved
plan executor rejects paths moving farther toward a limit from a near-limit
start. Joint4 is not covered by this Cartesian goal margin; ordinary URDF
bounds and collision checks still apply. Taught joint-space plans remain
separate and are not automatically margin-filtered.

Arrival requires reference/feedback and requested-position errors below
3 mm, rotation tracking error below 2 degrees, and a continuous 3-second
acceptance interval within a bounded settling timeout. It still uses FK
and does not independently measure physical TCP or grasp-center accuracy.

## Operation

Start in a supported, known posture and keep onsite supervision during
tuning. Do not stop/restart the hardware process while an elevated arm is
unsupported. Restarting resets integral state; do not resume pre-restart
saved trajectories without checking the current starting joints.

To roll back, start bringup with `right_position_integral_enabled:=false`.
Do not change a live loaded library or switch off the hardware to roll back
while the arms are unsupported.

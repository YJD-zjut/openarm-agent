# Fixed air X+20 variability check, 2026-11-02

One new fixed-reference forward/return pair was run with the existing Stage 3
controller and unchanged MIT parameters. The second forward repetition was
cancelled because the first pair already showed substantial off-axis motion.

| Segment | Reference FK delta (mm) | Actual-feedback FK delta (mm) |
| --- | --- | --- |
| X+20, 8 s | [+19.99, -0.01, -0.14] | [+22.85, -6.15, +14.26] |
| Reverse, 8 s | [-19.99, +0.01, +0.14] | [-19.39, +11.13, -4.21] |

The actual-feedback FK round trip, measured from the first motion sample to
the last post-publish sample, was [+3.48, +4.92, +10.05] mm. The 10-second
post-publish model-FK axis spans were [0.10, 0.06, 0.23] mm after forward and
[0.02, 0.06, 0.08] mm after reverse. These short observation windows do not
prove long-term hold or a physical emergency stop. Both execution scripts
reported `completed=true` with no runtime fault, which does not imply accurate
tracking. All Cartesian values are computed from encoder feedback and the
current URDF, not an independent physical TCP measurement.

The reference path was checked point-for-point against the first baseline,
and each segment passed a fresh model/MoveIt screen. The actual starting pose
was deliberately recorded rather than treated as matched to the first trial.
No gains, integral settings, calibration, URDF, TCP, or hand-eye values were
changed. The right arm was left at the mid reference with the controller
running; stopping publication retains the last target.

Raw captures:

- `logs/fixed_air_x20_capture_20261102_variability_01.json`
- `logs/fixed_air_x20_return_capture_20261102_variability_01.json`

Bounded-age CAN/FK reconstructions:

- `logs/fixed_air_x20_sync_20261102_variability_01.json`
- `logs/fixed_air_x20_return_sync_20261102_variability_01.json`

Decision: do not use this pair to select a Kp candidate or resume low-height
visual XY corrections. First establish why identical retained references can
have materially different actual poses and why this path couples X motion to
Y/Z movement. Do not infer a physical kinematic error solely from the URDF FK.

## Offline joint attribution

The bounded-age CAN analysis and signed FK decomposition are in
`logs/fixed_air_x20_pair_analysis_20261102_variability_01.json`. In this pair,
the reference-minus-actual errors at the mid start, X+20 endpoint, and returned
mid endpoint were, respectively (degrees):

| Joint | Mid start | X+20 end | Returned mid |
| --- | ---: | ---: | ---: |
| J1 | +1.355 | +1.246 | +0.306 |
| J2 | +0.765 | -0.415 | +0.765 |
| J3 | -0.306 | -0.787 | +0.131 |
| J4 | +1.836 | -0.306 | +1.814 |
| J5 | +0.809 | +0.044 | +0.787 |
| J6 | +0.699 | +0.787 | -0.087 |
| J7 | +0.656 | +0.831 | -0.546 |

J4's forward reference change was -7.563 degrees and its actual change was
-5.421 degrees. This is **not** by itself evidence that J4 failed to respond:
it started 1.836 degrees below the retained reference and ended only 0.306
degrees above it. The changing J4 error contributes approximately +13.10 mm
to the forward Z *increment error* in the local FK decomposition, but that
number is not a motor-level causal attribution. J2 and J5 also have markedly
different reference errors at the two endpoints. At the returned mid pose,
J1/J6/J7 have not regained their starting actual angles; their joint round-trip
residuals are approximately +1.049, +0.787, and +1.202 degrees. These explain
much of the model-FK round-trip residual, with cancellation among joints.

The first X+20/return pair shows similar endpoint-error patterns for J2, J4,
J5, J6, and J7. During the new pair, all seven joints had continuous paired
CAN command/feedback streams (about 1,380-1,425 motion samples per joint per
8-second segment, maximum paired-feedback gap 8-11 ms). Encoded Kp/Kd values
were constant, and motor state was enabled. This argues against a missing
command as the proximate cause; it does not establish the underlying cause of
the posture- and direction-dependent errors. No Kp candidate is justified by
this evidence alone.

## Retained-reference origin audit

The live-loaded library was confirmed in `/proc/9504/maps` and matches the
candidate manifest SHA-256. In `scripts/plan_fixed_air_xy_from_live.py`, the
kinematic path is generated from the CAN-decoded **command** joints, not the
CAN-decoded actual joints. In `scripts/run_fixed_baseline_reentry_segment1.py`,
the first sample of that path is published to the right forward position
controller. This choice avoids an immediate command-reference jump, but does
not make the measured robot pose equal to the path origin.

The candidate hardware implementation synchronizes position commands to
measured joints only on activation. During active control, `write()` sends
`pos_commands_` with the configured MIT gains and adds gravity torque
feedforward; it does not update the position target from the current feedback.
After the one-shot publisher exits, ROS topic inspection showed zero publishers
and one controller subscription, while CAN still showed all seven enabled
motors receiving the retained reference. The right gravity-feedforward setting
is enabled in the running bringup configuration. No integral position
compensator is present in this candidate hardware source; the physical motor
controller may still have behavior not observable from this source.

For this trial, reference-FK minus actual-feedback-FK at the mid start was
[+6.32, +2.39, +22.78] mm; at the X+20 endpoint it was
[+3.47, +8.52, +8.37] mm. The Z discrepancy shrank by 14.41 mm while the
reference path itself changed Z by only about -0.14 mm. This accounts for the
observed +14.26 mm actual-feedback FK Z increment algebraically. It does not
prove a physical TCP displacement or identify gravity, friction, gain, or
calibration as the motor-level cause.

Simply replanning from actual feedback is not a drop-in correction: the first
new command would replace the still-active retained target. At the mid start
the largest joint reference-to-actual difference was about 1.84 degrees
(J4), so such a replacement could create a step and change load support.
Any future actual-origin path needs an explicitly designed, bounded command
handoff and independent feedback/safety validation before hardware use. The
current audit made no such command change.

An offline IK calculation from the captured actual joints confirmed the
alternative would begin with a 1.836-degree maximum joint command step. Its
geometric endpoint differs from the current reference-origin endpoint by
[-6.33, -2.25, -22.77] mm in model FK. This is a target-semantics comparison,
not a screened or authorized motion path.

## Gravity-feedforward and motor-effort audit

The running candidate scales its KDL gravity estimate by 0.75, then clamps
individual feedforward terms to [6, 6, 3.5, 3.5, 2, 1.5, 1.5] in magnitude.
At the captured mid start, X+20 endpoint, and returned mid endpoint, the
model values computed from actual joints for J2/J4/J5 were respectively
[1.077, 3.282, 0.145], [1.113, 3.273, 0.158], and
[1.038, 3.290, 0.155]. All signs and magnitudes agree with the CAN-encoded
feedforward to protocol resolution. J4's observed CAN feedforward range over
both segments was 3.248-3.289, below its 3.5 software limit; J2/J5 were
also below their limits. No feedforward clamp or sign error was found in these
captured motions.

Median static-segment values decoded from matched CAN command/feedback frames
are shown below. `expected` is CAN feedforward plus encoded Kp times position
error plus encoded Kd times velocity error. Units are protocol-decoded effort,
not independently calibrated shaft torque.

| Pose | Joint | CAN feedforward | Expected MIT output | Feedback effort |
| --- | --- | ---: | ---: | ---: |
| Mid start | J2 | 1.068 | 1.974 | 1.912 |
| Mid start | J4 | 3.275 | 5.112 | 5.094 |
| Mid start | J5 | 0.144 | 0.330 | 0.320 |
| X+20 end | J2 | 1.095 | 0.617 | 0.567 |
| X+20 end | J4 | 3.262 | 2.952 | 2.933 |
| X+20 end | J5 | 0.154 | 0.164 | 0.154 |
| Returned mid | J2 | 1.015 | 1.896 | 1.833 |
| Returned mid | J4 | 3.289 | 5.125 | 5.094 |
| Returned mid | J5 | 0.154 | 0.335 | 0.325 |

The position term accounts for much of the difference between feedforward
and feedback effort, especially J4's approximately 1.8-degree mid-pose
reference error. This is consistent with a finite-gain MIT position loop
holding a posture-dependent equilibrium. It does **not** prove the physical
load, friction, or motor-output calibration, and cannot establish that 0.75
gravity scaling is wrong. The current evidence does not justify changing
gravity scale, Kp/Kd, torque caps, or resetting the retained reference.

## Actual-origin handoff feasibility

Read-only ROS control inspection showed that only
`right_forward_position_controller` is active. It claims each right-arm
`position` command interface, while each `effort` command interface is
available but unclaimed. The current controller configuration has no
right-arm effort controller. The installed forward-command package contains a
multi-interface controller plugin, but it is not configured or active here.
The hardware plugin exports position and effort separately and adds the
configured gravity feedforward to its effort command on each `write()`.

At the latest held mid pose, the nominal position-loop terms
`Kp * (retained_reference - actual_feedback)` were approximately
[+0.43, +0.88, +0.14, +1.84, +0.18, -0.03, -0.13] in MIT command-effort units
for J1-J7. These are not independently measured physical load torques. A
position-reference reset to actual feedback without simultaneous replacement
support would remove these terms in one control update. The current active
controller cannot atomically send both a new position target and a matching
effort term. Adding a separate effort publisher would be asynchronous; using
the available multi-interface plugin would require a controller switch and
validation of its startup, failure, and retained-command behavior. Neither
route is currently a verified in-place handoff.

Decision: do not deploy the offline `support_rebase` candidate or switch
controllers while this arm is holding the current pose. There is no safe
drop-in actual-origin reset in the current configuration. For the immediate
task, keep the existing retained-reference hold path and investigate bounded
actual-feedback endpoint correction only at a screened, obstacle-free height;
it must not be mistaken for a verified low-height grasp controller. No live
handoff or parameter change was performed in this audit.

# J1/J6 Direction Analysis

This is an offline analysis of the all-arm Kp +10% forward and reverse trials.
No robot command, gain, compensation, URDF, zero or TCP change was made.

## Evidence

- `logs/x10mm_kp_all110_stable_20261026/`
- `logs/xminus10mm_kp_all110_20261026_161219/`
- Machine-readable output: `joint_chain_offline.json` in the reverse directory.

Command/feedback curves use actual motor feedback and transmitted MIT position
references, not only client goals. The reverse target decreases as planned.
J1/J6 command velocity and feedforward torque codes are consistently 2047 in
both directions, the SDK's truncated zero-input encoding for a 12-bit signed
range. Kp/Kd codes stay constant. No saturation at command-field boundaries,
reversed target encoding or unexpected gain change appears in these logs.

J1 and J6 feedback status codes are always 1. Their maximum feedback gaps are
below 12.1 ms in these captures. Reported temperatures are at most 31 for J1
and 30 for J6. These observations do not certify hardware or thermal safety,
and do not establish the motor's internal current/torque limits.

## Absolute Error, Not Only Increment

| Joint | Reverse Initial Error | Reverse End Error | Error Sign During Motion |
| --- | ---: | ---: | --- |
| J1 | +5.399 deg | +4.326 deg | Positive throughout |
| J6 | +1.658 deg | +0.197 deg | Positive throughout |

Error is transmitted reference minus measured position. Although both targets
decrease on the reverse path, neither crosses below actual position. Thus a
decreasing position target does not demonstrate a negative proportional term.
The reverse motion reduces existing positive position error and positive
proportional effort; it is not a controlled comparison of positive versus
negative net motor effort. J1's load support and J6's small final proportional
effort are confounded with friction and history.

Using the SDK's configured decoding ranges, J1 reported endpoint effort falls
from about +6.13 to +4.90, and J6 from about +0.369 to +0.033. These are motor
telemetry estimates, not independently calibrated torque measurements. They
are consistent with decreasing positive effort, not proof of its cause.
The nominal Kp*error calculation is only a proxy and does not establish the
firmware's net torque, scaling, damping, current saturation or friction.

The tiny negative decoded velocity averages must not be interpreted as steady
physical drift: zero quantizes near the center of an odd 4095-count range;
position feedback and its time history are the relevant movement evidence.

## Source Trace

The tested hardware `write()` sends DEFAULT_KP, DEFAULT_KD, pos_commands,
vel_commands and tau_commands directly to `mit_control_all`. Motor positions
are read directly to joint states in the same index order. Only position
interfaces are claimed by the forward position controller. The examined source
and captured frames do not show a separate reverse-direction branch or sign
flip for J1/J6. No gravity feedforward or position integral is present in this
tested chain. Software consistency does not independently verify real kinematics.

Sources in `generated/stage3_kp_all_20261026/src/`:

- `openarm_hardware/src/v10_simple_hardware.cpp`, `write()` and `read()`.
- `openarm_hardware/include/openarm_hardware/v10_simple_hardware.hpp`, gains and motor types.
- `openarm_can/src/openarm/damiao_motor/dm_motor_control.cpp`, MIT encoding/decoding.
- `openarm_can/include/openarm/damiao_motor/dm_motor_constants.hpp`, SDK ranges.

## Bounded Next Step

Do not escalate all Kp or infer a reverse-command bug from small reverse
increments alone. The next useful experiment is a single reviewed J6-only
direction comparison in clear air, with all other joint command references
unchanged. Select endpoints within previously screened reachable wrist range,
verify the intended position-error signs, continuous reference transition,
collision clearance and actual feedback before sending. A sign change of the
position error still does not guarantee net torque reversal under load.

This experiment is a finite diagnostic, not an offset compensation algorithm
or an automatic gain-search routine. No such experiment was executed by this
offline analysis. If J6 tracks both error signs, prioritize load/static-error
and history effects in the Cartesian command chain; if it does not, narrow
checks to motor-side response and friction rather than adding upper-level
integral or reference offsets. No mechanical or firmware root cause is proven.

## Subsequently Approved J6-Only Experiment

Evidence: `logs/j6_direction_20261026_162236/`. Only the J6 position reference
changed. Other six transmitted references were exactly constant in the trace;
their actual endpoint changes were below approximately 0.003 degrees.
Gains, integral, feedforward torque and velocity inputs were not changed.
244 model checks passed; physical attachment geometry is not fully modeled.

Targets were the initial actual J6 angle +/-0.02 rad, inside wrist references
already used on the clear-air route. Each segment took approximately 3 seconds,
followed by 10 seconds of observation. The second segment was gated on fresh
feedback, stable endpoint and no wrong-direction first response. There was no
automatic return after the positive endpoint.

| Metric | Negative Segment | Positive Segment |
| --- | ---: | ---: |
| Encoded reference change | -1.355 deg | +2.295 deg |
| Actual change | -1.115 deg | +0.503 deg |
| Final reference-minus-actual error | -0.044 deg | +1.749 deg |
| Reported endpoint effort (SDK units) | -0.022 | +0.390 |
| First observed 0.1-degree response | 1.28 s | 2.20 s |

The position error and reported effort did change sign. Therefore the motor
is demonstrably capable of both motion directions in this experiment, but
positive-direction tracking remained inadequate even with positive position
error. The earlier Cartesian reverse test's non-crossing error explains why
it did not establish a reverse-drive test; it is not a complete explanation
of this new positive steady error.

The two segments have different starting equilibria and amplitudes. They are
not an equal-amplitude, identical-initial-state comparison, and do not prove
an intrinsic firmware direction defect. Gravity/load, friction and cable
forces remain unresolved. SDK effort telemetry does not establish physical
torque or internal current limiting. Do not add compensation or escalate all
joint gains based on this single pair.

No discernible J6 movement appeared in the last 10-second post-publisher
window. Current reference is the positive target, approximately 0.723087 rad;
actual J6 is approximately 0.692569 rad. The original observation reference
was not restored. Subsequent tests must use fresh feedback rather than assume
the arm is at the positive commanded angle.

## J6 Kp 14.52 Follow-Up

The independent candidate `generated/stage3_kp_j6_1452_20261026/` changes only
J6 Kp from 13.2 to 14.52; the transmitted gain is approximately 14.4078 after
12-bit encoding. All other arm gains, Kd, gripper and compensation settings
remain unchanged. It was cold-loaded at low pose with operator support,
then independently observed after release before restoring the observation pose.

The restored actual J6 angle did not match the previous initial state. The old
negative target was above this new actual position, so no claim of a repeated
negative-error test was made. Establishing that reference gave an endpoint
0.1967 degrees below the old negative endpoint. The original strict comparison
stopped without sending its positive segment; this record is retained at
`logs/j6_kp1452_direction_20261026_163509/`.

The already approved positive target was subsequently measured in a separate
trial, explicitly labeled as a different-initial-state response, not a strict
gain-only A/B. The 0.003-rad baseline matching criterion remains a comparative
quality flag for this measurement; freshness, absolute motion boundaries,
stable baseline, intended positive error, other reference invariance, joint
limits and model checks remain enforced. Evidence:
`logs/j6_kp1452_positive_20261026_163850/`.

| Metric | Kp 13.2 | Kp 14.52 |
| --- | ---: | ---: |
| Positive command change | +2.295 deg | +2.295 deg |
| Actual starting angle | 0.683795 rad | 0.680362 rad |
| Actual displacement | +0.503 deg | +0.699 deg |
| Actual final angle | 0.692569 rad | 0.692569 rad |
| Final reference-minus-actual error | +1.749 deg | +1.749 deg |
| Reported effort, SDK units | +0.390 | +0.427 |

The increased travel is accounted for by the different initial angle: final
position did not improve in this trial. This does not establish the root cause
or prove that larger gains can never help. It does not establish internal
current saturation. Do not continue automatic gain escalation or describe the
0.699-degree travel alone as improved tracking. No discernible J6 drift appeared
in the subsequent 10-second post-publisher observation.

Current candidate remains active holding the positive reference near
0.723087 rad, while actual J6 is near 0.692569 rad. No automatic return or
rollback was performed. Other six transmitted references remained unchanged
through the final positive trial.

## Camera-Removed Follow-Up

The operator reported removing the wrist camera; bracket removal was not
confirmed, so this is not labeled a completely unloaded wrist. No driver
was running at the initial check. Both buses answered 8/8 state queries,
all with state code 0. Source snapshot:
`logs/j6_unloaded_state_before_start_20261026_01.json`.

The same J6 Kp14.52 candidate and other gains were restored without changing
geometry, zero, TCP, feedforward or motor registers. Only the right arm was
enabled. Fresh left-arm state was included in the model path screen. Startup
feedback checks and the screened ready-to-observation route passed. Evidence:
`logs/j6_camera_removed_restore_20261026/`.

The same absolute J6 preparation and positive references were used. This is a
payload comparison, not a new negative-direction validation: preparation may
start on either side of that reference. The same sign, baseline stability,
freshness, command invariance, joint envelope and model checks were retained.
Starting differences were recorded, not silently corrected with offsets.
There was one positive response measurement and no automatic return.

| Metric | Camera Attached | Camera Removed |
| --- | ---: | ---: |
| Configured J6 Kp | 14.52 | 14.52 |
| Command change | +2.295 deg | +2.295 deg |
| Actual change | +0.699 deg | +0.713 deg |
| Actual start | 0.680362 rad | 0.680487 rad |
| Actual endpoint | 0.692569 rad | 0.692931 rad |
| Final error | +1.749 deg | +1.728 deg |
| Reported endpoint effort, SDK units | +0.427 | +0.423 |

The approximately 0.0207-degree endpoint change is on the order of one encoded
position tick (0.02186 degrees), not evidence of a meaningful tracking repair.
This single comparison does not support blaming the camera's added mass alone.
It does not exclude other load, friction, position-dependent transmission or
motor/firmware effects, nor prove that the bracket is unobstructed. No further
gain escalation or controller change was made.

Evidence: `logs/j6_camera_removed_direction_20261026_170607/`, including raw CAN,
actual/reference traces, `analysis.json`, `comparison.json`, and CSV curves.
Afterward the driver remains active holding the final positive reference;
the arm was not automatically returned or disabled. The camera is absent,
and no vision or grasping task was run.

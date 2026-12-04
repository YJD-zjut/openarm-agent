# Actual-Relative X+20mm Result

## Approved Scope and Generation

One actual-relative X+20mm target, with actual starting orientation retained
as desired orientation. Existing driver27848 and sealed J4Kp58.08 candidate
were unchanged. No gain, gravity scale/cap, reference reset, support offset,
integral, TCP, URDF or calibration changes. Left remained inactive/disabled;
grippers were not activated. No visual servo was used.

Fresh five-second passive CAN checks confirmed stable right actual/command,
all seven enabled, current left geometry and continuity with the prior retained
reference. Existing continuous-seed IK generated a path beginning exactly at
the retained command and ending at actual-start TCP +[20,0,0]mm. This required
a continuous0.842deg command-orientation transition to the actual orientation,
not a physical attitude reset.1056 model samples passed. Predicted gravity
remained within unchanged caps. Eight-second temporal sampling gave maximum
joint speed0.03086rad/s, within the existing0.15rad/s guard.

Evidence: `logs/actual_relative_x20mm_20261027_1647/` contains preflight,
plan, raw CAN capture, execution samples, `analysis.json` and `mit_analysis.json`.
The sender's initial generic constructor message says14seconds; the actual
segment schedule in plan/execution uses8seconds, followed by3+12seconds of
endpoint holding and10seconds of passive post-publisher observation.

## Independent Endpoint Result

The sender completed without a guard fault. This does not mean tracking passed.
Baseline/endpoint means use their final two seconds. The frozen goal uses the
fresh preflight actual snapshot; its difference from the subsequent baseline
mean is preserved rather than silently redefined in analysis.

| Metric | Result |
| --- | --- |
| Desired actual XYZ displacement | [20,0,0]mm |
| Encoded target relative to baseline actual TCP | [19.964,-0.0005,-0.068]mm |
| Actual XYZ displacement | [11.039,-1.010,-8.200]mm |
| Actual minus frozen desired goal | [-9.003,-1.018,-8.237]mm |
| Position error to frozen goal | 12.245mm |
| Actual orientation change | 1.991deg |
| First X change above0.5mm from ramp start | 3.422sec |
| Post-publisher XYZ span | [0.117,0.144,0.093]mm |
| Post-publisher first/last two-second mean change | [0.0022,-0.0015,0.0019]mm |

All measurements are encoder feedback plus software FK, not independent
physical metrology. The ramp-onset number is not a full-step response latency.
No downward task displacement was requested, but actual FK Z decreased8.2mm.
This cross-axis movement must not be described as a successful horizontal test
or hidden by the no-descent command-scope flag.

## Joint Evidence

Compare final absolute targets against initial actual positions, not merely
reference increments:

| Joint | Target minus initial actual deg | Actual change deg | Final reference-minus-actual deg |
| --- | --- | --- | --- |
| J1 | 3.003 | 0.503 | 2.500 |
| J2 | -3.257 | -2.907 | -0.350 |
| J3 | -0.525 | 0.000 | -0.525 |
| J4 | -5.988 | -5.464 | -0.525 |
| J5 | 0.940 | 0.219 | 0.721 |
| J6 | 2.907 | 1.158 | 1.749 |
| J7 | -0.238 | -0.020 | -0.219 |

J1/J6 retained significant absolute errors despite continued endpoint commands.
At endpoint, decoded J1 P approximately2.878 plus FF4.312 SDK units, reported
effort approximately7.134; J6 P0.440 plus FF-0.012, reported effort0.418.
These are not independent shaft torque measurements and do not prove a
friction value, torque/current limit or firmware defect. Do not label the
entire Cartesian error a J1/J6-only cause; other joint errors also contribute.

## Conclusion and Stopping Boundary

The encoded geometric target is now correctly actual-relative to quantization
accuracy. Actual tracking still fails, with significant cross-axis motion.
This separates target-definition error from persistent execution limitations;
it does not establish that reference-relative planning was the sole root cause.
There is no basis to add a universal scale multiplier, resume visual servo or
claim reliable local action execution.

No additional automatic motion, reverse, descent, closure or return was sent.
Driver27848 retains this test's final target, not the prior observation command.
Post-publisher feedback was stable over the recorded window; that is neither
a certified stop mechanism nor evidence of endpoint accuracy. The model-only
MoveIt process was stopped after analysis (known teardown crash, separate from
the continuously running hardware process).

Next diagnosis should remain limited to the loaded position/effort chain and
the persistent absolute endpoint errors, particularly J1/J6, while retaining
the other joints as context. No new gain experiment or controller replacement
is authorized by this result. Prefer existing evidence over further repeated
motion; independently approve any subsequent finite hardware comparison.

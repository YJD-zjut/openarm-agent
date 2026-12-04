# Isolated J6 Negative-Direction Test

## Scope

One separately approved finite joint test. Driver27848, unchanged sealed
J4Kp58.08/gravity candidate. Only J6 reference changed. Other arm references
remained constant, left stayed inactive/disabled and grippers were excluded.
No gain, gravity, integral, support reset, URDF or calibration changes.

Fresh actual J6 was0.72995346rad, retained reference0.75741970rad. Desired
target was actual minus0.020rad,0.70995346rad. Required reference change was
-2.720deg, smaller than the previously reviewed3.060deg J6 excursion.484 model
samples and unchanged gravity caps passed. Eight-second ramp maximum joint
speed0.01112rad/s. Existing monitored sender then held the target and recorded
ten seconds after publisher exit. No automatic return or second test followed.

Evidence: `logs/j6_actual_negative_002_20261027_1702/`, including raw CAN,
plan, execution, `analysis.json` and `mit_analysis.json`.

## Actual Feedback Result

| Metric | Result |
| --- | --- |
| Encoded J6 target relative to baseline actual | -1.1584deg |
| Actual J6 change | -1.3049deg |
| Final reference minus actual J6 | +0.1465deg |
| Other joints net change | at most0.0016deg at phase-mean resolution |
| Actual TCP XYZ change | [0.726,-0.040,0.007]mm |
| First J6 negative change above0.1deg from ramp start | 4.375sec |
| Ten-second post-exit J6 feedback span | one tick,0.02186deg |
| Ten-second post-exit XYZ span | [0.167,0.045,0.094]mm |

Mean joints do not establish sub-encoder-resolution instantaneous accuracy.
TCP is software FK from encoder feedback, not independent physical metrology.
The joint test intentionally does not preserve TCP orientation; it is not a
Cartesian alignment/grasp operation. Sender completed without a guard fault.

J6 fixed encoded Kp14.4078/Kd0.69963, velocity code2047 and FF code2045
remained unchanged. Baseline positive position error1.574deg gave P0.3957
SDK units; endpoint error approximately0.147deg gave P0.0370. FF stayed
-0.01221. Endpoint reported effort approximately0.0131 SDK units is not an
independent shaft torque measurement.

## Interpretation

This test demonstrates negative-direction J6 movement close to its absolute
target in this pose. It does not prove general J6 accuracy, repeatability,
direction symmetry or restored whole-arm task-space motion. Earlier positive
motion ended with substantially larger J6 error, but those were multi-joint
tests from different states; they are not a clean isolated direction comparison.

Do not call the4.375second threshold crossing a pure motor response delay:
the smooth reference initially remained above actual, consuming old positive
position error before reaching a negative actual-relative target. The exact
reference/initial-actual crossing time is included in `analysis.json`.

Next finite comparison, only with separate approval, is the corresponding
positive-direction J6 absolute target in a fresh reviewed state, with all
other references unchanged and the same gains, ramp and feedback checks.
Do not automatically compensate, increase gains or return to the older
reference. Driver remains active at the new J6 reference near0.709735rad
after wire quantization; it no longer holds the previous horizontal-test target.

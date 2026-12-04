# Isolated J6 Direction Pair

## Positive Test Scope

Operator approved the corresponding positive-direction comparison after the
negative test. Driver27848 and its sealed control library remained unchanged.
Only J6 reference was changed; other arm references were retained. No gain,
gravity scale/cap, integral, reference reset, SDK, TCP or calibration changes.
Left stayed inactive/disabled and grippers were not activated.

Five-second passive baseline passed. Actual J6 approximately0.707065rad,
retained command0.709735rad, target actual+0.020rad =0.727065rad. Reference
change0.993deg was below the prior reviewed3.060deg excursion.484 model
samples and gravity-cap checks passed. Maximum8second-ramp speed0.004062rad/s.
Sender completed without monitoring fault, then held and recorded10seconds
after publisher exit. No second motion or automatic return followed.

Evidence: `logs/j6_actual_positive_002_20261027_1706/` plan, preflight, raw CAN,
execution, `analysis.json`, `mit_analysis.json`. Negative comparison:
`logs/j6_actual_negative_002_20261027_1702/`.

## Results

| Metric | Negative test | Positive test |
| --- | --- | --- |
| Encoded target relative to baseline actual | -1.1584deg | +1.1341deg |
| Actual J6 change | -1.3049deg | +0.1704deg |
| Final reference-minus-actual J6 | +0.1465deg | +0.9637deg |
| Actual endpoint J6 | 0.707178rad | 0.710082rad |
| First change above0.1deg from ramp start | 4.375sec | 7.583sec |
| Post-exit J6 span | 0.02186deg | 0.02186deg |

Small target differences from +/-0.020rad arise from wire quantization and
preflight-snapshot versus baseline-mean differences, not relaxed tolerances.
Positive test's other joint phase-mean changes were at most0.00092deg; this
does not establish instantaneous precision below the encoder tick. Positive
TCP model change was[-0.089,0.006,0.004]mm, not a Cartesian translation test.
Post-exit XYZ spans[0.167,0.045,0.094]mm and mean drift
[-0.0012,0.0013,0.0000]mm over the recorded window were small.

Feedback and TCP use encoder/software FK, not independent physical metrology.
These ramp threshold times are not pure motor response latencies; starting
position errors and reference trajectories differ between directions.

## MIT Accounting

Positive endpoint CAN J6 position code equals the quantized planned target.
Encoded Kp14.4078, Kd0.69963, velocity code2047 and FF code2045 remained
unchanged. Positive endpoint P approximately0.2423 SDK units, D0.00090,
FF-0.01221, total0.2309; reported effort approximately0.2216. Positive error
persisted throughout endpoint holding. Negative endpoint P approximately0.0370,
FF-0.01221 and reported effort0.0131. Reported effort is not independent shaft
torque; do not infer motor current saturation, friction or delivered physical
torque solely from these values.

## Conclusion and Boundary

This pair gives concrete evidence of unequal small-motion response near this
posture with fixed other-joint references and unchanged control parameters.
It is not the earlier reference-increment-versus-actual-increment ambiguity:
both endpoints were explicitly defined relative to fresh actual J6 feedback.
Negative response close to target does not establish general J6 health;
positive undertracking does not prove that all normal-amplitude motion fails.
Different starting equilibrium and force histories still limit causal claims.

The remaining issue is in physical response/equilibrium of this joint/control
configuration, not a demonstrated failure to send its position target. Causes
such as load mismatch, friction/hysteresis and motor-side limits remain
unseparated. Do not automatically raise Kp, add compensation, repeat more
identical microprobes, or resume local visual servo from this result.

Next action should be a finite load/configuration comparison with a stated
hypothesis and approval, using existing evidence first. Any raw configuration
read must occur only with the active SDK driver stopped after a separately
reviewed supported low-pose handover; no live register query is authorized.
No such handover or configuration change was performed here. Driver27848
continues holding the new J6 reference approximately0.726902rad; it has not
returned to the older observation or negative-test reference.

# J6 Normal Positive5degree Result

## Scope and Review

User approved the separate positive test after establishing and observing the
lower baseline. Five-second passive feedback confirmed actual J6 approximately
35.310deg. The new absolute target was actual+5deg =40.310deg, safely below the
unchanged45deg model limit with the existing0.05rad margin. This is distinct
from the earlier unexecuted45.7deg proposal that was blocked by the limit.

Only J6 reference changed. All other references, driver27848, MIT gains,
gravity scale/caps, SDK and model were unchanged. Left remained inactive/
disabled; grippers were excluded.484 model validity checks passed. Predicted
eight-second quintic peak velocity0.02179rad/s and FF caps passed unchanged.
Sender then independently held/observed the endpoint and recorded10seconds
after publisher exit. No automatic return or further probe followed.

Evidence: `logs/j6_positive5_from35_20261027_1726/`, containing preflight,
plan, raw CAN, execution, `analysis.json` and `mit_analysis.json`.

## Actual Feedback Results

| Metric | Result |
| --- | --- |
| Actual baseline J6 | 35.3099deg |
| Encoded absolute target | 40.2933deg |
| Encoded target relative to actual baseline | +4.9834deg |
| Actual endpoint J6 | 39.0474deg |
| Actual J6 movement | +3.7375deg |
| Final reference-minus-actual error | +1.2458deg |
| Reference change from prior offset command | +5.3112deg |
| First positive change above0.1deg from ramp start | 3.109sec |
| Final5second endpoint hold J6 span | zero at encoder resolution |
| Post-publisher10second J6 span | zero at encoder resolution |
| Post-publisher XYZ span | [0.157,0.105,0.114]mm |

Other joint mean changes were at most0.0082deg. Feedback/FK TCP displacement
[-1.969,0.306,0.524]mm is incidental to the wrist joint diagnostic, not proof
of a successful Cartesian move. The ramp onset is not pure full-step latency.
Encoder/software FK does not establish independently measured physical angles
or TCP geometry. Sender completion without guard fault is not arrival success.

J6 endpoint decoded P approximately0.3133, FF+0.03175 and reported effort0.3354
SDK units. These are not independent shaft torque/current measurements and
do not identify friction, motor limiting or load mismatch as a unique cause.

## Finite Diagnosis Conclusion

J6 can execute normal-amplitude positive motion in this tested configuration;
the earlier weak1degree response does not establish a completely failed joint
or inability to execute ordinary motion. Nevertheless its approximately1.25deg
remaining error did not disappear during endpoint or post-publisher holding.
The measured movement is approximately75percent of the encoded actual-relative
request in this single test; do not adopt that ratio as a universal correction,
minimum usable action scale or a proven repeatability result.

Close this batch of J6 amplitude/direction trials rather than automatically
repeating them or escalating gains. Whole-arm horizontal tracking previously
also involved other joints; this result does not repair that chain or approve
visual servo/grasping. Task acceptance should evaluate residual physical
effects and coarse task execution separately from fine local action execution.
No new hardware change or experiment is authorized by this conclusion.

Driver retains target J6 approximately40.293deg, with actual approximately
39.047deg; J5 remains in the changed posture. This is not the former grasp
observation state. No disable/reset, descent, closure or return was performed.
The model-only MoveIt process was stopped after recording the result.

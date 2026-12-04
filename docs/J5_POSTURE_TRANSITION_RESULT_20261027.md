# New J5 Posture Transition Result

## Approved Scope

The user approved continuing with the new path preview. Fresh five-second
passive right/left feedback and command stability matched its initial state.
The model review was rerun rather than treating the older preview as fresh:
484 samples passed, gravity caps remained unchanged and predicted quintic
peak velocity0.08203rad/s was below the existing bound. An explicit separate
execution plan was created without changing the non-executable preview.

Only J5 reference increased0.35rad over8seconds. Other six references were
unchanged, including J6. Existing driver27848, gains, gravity scale/caps,
SDK and model remained unchanged. Left stayed inactive/disabled, grippers
were excluded. No reference reset or additional support compensation.

Evidence: `logs/j5_posture_transition_20261027_1716/`, containing snapshot,
passive samples, refreshed review, explicit plan, raw CAN capture, execution,
`analysis.json` and `mit_analysis.json`.

## Observed Result

| Metric | Result |
| --- | --- |
| Encoded J5 reference change | 20.043deg |
| Actual J5 change | 19.736deg |
| Final J5 reference-minus-actual | 1.027deg |
| Actual J6 change with unchanged reference | 0.00513deg at phase-mean resolution |
| Final J6 reference-minus-actual | 0.9566deg |
| Actual TCP XYZ change | [-38.792,40.173,9.739]mm |
| Actual orientation change | 19.735deg |
| Last5second hold per-joint span | at most one tick0.02186deg |
| Post-publisher10second per-joint span | at most one tick0.02186deg |
| Post-publisher XYZ span | [0.127,0.063,0.096]mm |
| Post-publisher mean drift | [-0.0094,-0.0037,-0.0072]mm |

All actual values derive from encoder feedback/software FK, not independent
physical metrology. Phase means smaller than a tick do not prove finer
instantaneous precision. Small change in J6 means it did not measurably move
at the scale of its approximately0.96deg residual error.

## Load-Contrast Evidence and Limits

J6 decoded gravity FF changed from-0.01221 to+0.03175 SDK units, consistent
with the expected sign change of the model gravity. Reported effort changed
from0.21974 to0.26132 SDK units. This is model-shaped FF and motor telemetry,
not independently verified real load or shaft torque. J6 reference stayed
0.726902rad; actual endpoint approximately0.710206rad, close to its old
positive-test equilibrium despite the changed J5 posture.

This stage already compares static holding under the same J6 reference and
a new wrist configuration. It shows no meaningful repair of J6's residual
error in this single contrast. It does not exclude other pose-dependent load,
friction or firmware mechanisms and does not justify claiming gravity is
irrelevant. J5's successful approximately20deg motion also must not be used
to claim accurate small Cartesian motion or restoration of all-joint tracking.

## Endpoint and Boundary

Sender completed without monitoring fault. Only the approved posture change
was executed. No J6 positive/negative probe, automatic return, descent,
closure or visual-servo motion followed. Driver27848 continues supporting
the new J5 command approximately1.327726rad and unchanged J6 command
approximately0.726902rad. Actual geometry now differs from the old grasp/
observation posture, so do not execute old absolute grasp trajectories.
Model-only MoveIt was stopped after the result analysis.

Do not automatically repeat another J6 motion merely because the posture
transition succeeded. The unchanged-reference static comparison is itself a
result; any next diagnostic must specify what unresolved hypothesis it would
distinguish, preserve observed absolute errors and require separate approval.

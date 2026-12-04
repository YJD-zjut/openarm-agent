# J6 Positive5degree Plan Blocked

User approved reviewing a single normal-amplitude actual-relative +5degree
test. No motor motion command was sent. Existing driver27848 retains the
previous J5 posture target. Model-only MoveIt was stopped after the check.

The candidate failed the joint-limit check before creation of an execution
plan or invocation of a sender. Follow-up passive feedback confirmed actual
J6 approximately40.709degrees, retained reference41.648degrees. Actual+5degree
target45.709degrees exceeds the unchanged URDF upper limit44.99999degrees,
independently of the additional planning margin. This is not merely a failure
of a stricter margin. Limits, model, zero and gains were not changed.

Evidence: `logs/j6_positive5deg_blocked_20261027_1721.json`.

The earlier recommendation to start +5degrees directly from the current
position omitted its remaining joint-limit margin. Do not clip the endpoint,
loosen limits or describe this as a motor motion failure: the test was not run.

A bounded alternative is to establish a lower baseline near35degrees with
other references unchanged, inspect its actual endpoint/holding, and only
after separate review test actual-relative +5degrees toward approximately
40degrees. A fresh target from the measured lower baseline is required;35/40
are proposal values, not recorded actual poses or an approved execution plan.
Both paths require fresh-state, collision, gravity-cap and speed checks with
independent endpoint acceptance. No automatic two-segment round trip, disable,
support reset or additional compensation is permitted by this review.

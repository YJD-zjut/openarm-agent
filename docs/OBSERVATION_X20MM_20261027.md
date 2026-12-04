# Observation X+20mm Test

## Scope and Runtime

Operator approved one X+20mm stage after power-cycle recovery. Driver27848
loaded the sealed `stage3_gravity_j4_kp5808_20261027` library, SHA256
`efc2808dae07df5c8e659e19a4f642e59eba1166b65860d852ab402cc60db208`.
Gains, gravity scale/caps, SDK, URDF, TCP and calibration were unchanged.
Left hardware was configured inactive for fresh state acquisition, not enabled;
grippers were not activated. Model-only MoveIt was stopped after the test.

Planner CLI now accepts an explicit source result, output directory and left
state plan, only with `--fresh-20mm`. It still requires a fresh five-second
passive right-arm baseline matching the recorded command, continuous IK,
existing speed/increment limits, model checks and unchanged gravity caps.
Old records were not overwritten. Left state came from the preceding fresh
recovery review, not a continuously tracked geometric environment.

## Execution and Measurements

Evidence: `logs/observation_x20mm_20261027_1633/` contains plan, preflight,
raw CAN capture, execution samples and `analysis.json`.880 model samples
passed. The eight-second command ramp was followed by endpoint holding and
ten seconds of passive post-publisher observation. Sender completed without
a guard fault. That is not a claim of accurate task execution.

All distances below are encoder feedback plus software FK, not independent
physical metrology. Baseline and endpoint positions use the final two seconds
of their respective phases.

| Metric | Result |
| --- | --- |
| Encoded command XYZ displacement | [19.941,-0.030,-0.119]mm |
| Actual XYZ displacement | [14.209,-2.218,0.420]mm |
| X response ratio | 0.713 |
| Actual orientation change | 0.530deg |
| J2 commanded / actual change | -3.388 / -2.098deg |
| J4 commanded / actual change | -5.945 / -4.213deg |
| First X displacement above0.5mm from ramp start | 2.172sec |
| Post-exit XYZ span | [0.034,0.081,0.038]mm |
| Post-exit first/last two-second mean change | [-0.0014,0.0033,0.0015]mm |

The onset metric is measured during a smooth ramp, not full-step latency.
J3 feedback had no resolved net change despite a0.131deg command increment.
J2/J4 endpoint reference-minus-actual errors were -0.022/-0.161deg; other
joints retained errors, so these small two-joint endpoint errors do not imply
correct Cartesian execution.

## Interpretation and Boundary

This finite normal-amplitude test demonstrates positive X response and
substantial J4 travel in this posture. It does not establish repeatability,
reverse-direction response, a minimum usable action scale or assembly accuracy.
The earlier10mm trials started differently and had different ramp timing;
do not attribute the improvement solely to amplitude or a gain change.
Remaining X undertravel is approximately5.73mm relative to encoded command,
with2.22mm cross-axis motion. Do not treat this as passing a3mm assembly
accuracy criterion or compensate by a universal1/0.713 multiplier.

Driver remains active at the final command, with no automatic return, disable,
reverse,30mm extension, descent, grasp or visual servo. Further approved work
should use a bounded repeat/reverse comparison and fresh feedback, rather
than another automatic gain increase or an unvalidated upper-layer correction.

## Checks

11 planner/path-sampling tests and8 sealed-candidate/activation-audit tests
passed. These do not substitute for the recorded real feedback or external
physical alignment checks.

## Separately Approved Reverse Test

Evidence: `logs/observation_x20mm_reverse_20261027_1636/`. Fresh five-second
passive state/command checks passed for the right arm; all left arm motors
were confirmed disabled and their current geometry was read passively.
The original spatial command path was reversed, with its first point matched
to the current encoded reference.880 model checks, existing joint increment
and speed gates, and gravity cap checks passed. No gains or support offsets
were changed. The eight-second reverse ramp and subsequent observations
completed without a monitoring fault; no further motion followed.

| Metric | Reverse result |
| --- | --- |
| Encoded command XYZ displacement | [-19.941,0.030,0.119]mm |
| Actual XYZ displacement | [-8.779,1.745,5.818]mm |
| X response ratio | 0.440 |
| Actual orientation change | 1.304deg |
| Return minus original actual XYZ | [5.433,-0.479,6.235]mm |
| Actual round-trip position / orientation discrepancy | 8.284mm /1.561deg |
| First negative X displacement above0.5mm from ramp start | 3.502sec |
| Post-exit XYZ span | [0.158,0.144,0.127]mm |
| Post-exit mean drift | [0.0101,-0.0035,0.0073]mm |

| Joint | Forward command/actual deg | Reverse command/actual deg |
| --- | --- | --- |
| J1 | 2.492 /2.055 | -2.492 /-0.507 |
| J2 | -3.388 /-2.098 | 3.388 /2.098 |
| J3 | 0.131 /0.000 | -0.131 /0.000 |
| J4 | -5.945 /-4.213 | 5.945 /4.233 |
| J5 | 1.027 /0.874 | -1.027 /-0.240 |
| J6 | 3.060 /2.779 | -3.060 /-1.352 |
| J7 | -0.656 /-0.657 | 0.656 /0.042 |

These results show history-dependent actual endpoints in this single pair,
not a universally calibrated gain or proven root cause. J2/J4 return travel
was close to their forward travel; other joints did not return to their prior
actual positions. Smaller reverse travel alone does not prove reverse tracking
failure: see `X20MM_TARGET_SEMANTICS_20261027.md`. Position-dependent load,
friction, persistent reference error and other control-chain causes remain
unseparated. Encoder/FK consistency still does not establish physical accuracy.
Stopping appeared stable at feedback resolution during the ten-second window,
but motion tracking did not meet the proposed predictable/repeatable criterion.
Do not resume visual servo, apply a scalar compensation, or automatically
increase gains. Next work should compare the existing per-joint command,
feedback and decoded MIT effort histories for this pair, starting with J1/J6
and retaining the other joints as context, before proposing another experiment.
Driver27848 retains the returned observation command; actual position differs
from the original observation feedback. Do not report it as physically restored.

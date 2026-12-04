# J6Kp20 Positive Endpoint Result

## Scope

One approved independent positive test after the new candidate's lower-baseline
approach. The baseline review had already flagged different actual J2/J4/J7
states from the old trial; this was a functional measurement, not strict
gain-only A/B. No offsets or reference reset were added to force a match.

Fresh five-second passive stability checks passed. Only J6 reference changed.
The original positive trial's nominal target was reused so its encoded
endpoint matched40.29327deg exactly, avoiding a new actual-relative target
shift.484 model samples, unchanged0.05rad joint margins and gravity caps passed.
Eight-second ramp peak velocity0.02188rad/s. Other references, Kd, FF shaping,
SDK, model and left/gripper states remained unchanged. Driver33316 remained
the sealed J6Kp20 candidate. No reverse or automatic return followed.

Evidence: `logs/j6kp20_positive_endpoint_20261027_1752/`: preflight, plan,
raw CAN, execution, `analysis.json` and `mit_analysis.json`.

## Actual Endpoint

| Quantity | Old nominal Kp14.52 | New nominal Kp20 |
| --- | --- | --- |
| Encoded Kp | 14.4078 | 19.9023 |
| Encoded J6 absolute target | 40.2933deg | 40.2933deg |
| Actual J6 baseline | 35.3099deg | 35.1132deg |
| Actual J6 endpoint | 39.0474deg | 39.2441deg |
| Actual J6 travel | 3.7375deg | 4.1310deg |
| Final reference-minus-actual | 1.2458deg | 1.0491deg |

The0.3934deg extra travel includes0.1967deg from the lower initial actual
angle. The actual endpoint improvement is only0.1967deg. Do not use travel
alone to claim that gain tuning improved tracking by0.3934deg.

New actual J2/J4 baseline differences were approximately-1.552/-2.164deg,
and J7+0.428deg. These exceed the predeclared comparative-quality allowance;
changes cannot be attributed entirely to the J6Kp adjustment. Fixed-state
counterfactual prediction was0.9019deg residual; real residual1.0491deg.
The discrepancy does not prove a unique load/friction/current-limit cause.

J6 feedback was constant at encoder resolution in both the final5second
endpoint interval and10second post-publisher interval. Other joint spans
were at most0.02186deg. Post-publisher XYZ spans[0.153,0.178,0.108]mm,
with mean changes[-0.0017,0.0058,-0.0004]mm. No guard fault occurred.
These are encoder/software-FK measures, not independent physical metrology
or a certificate of long-term holding/safe stopping.

Endpoint captured J6Kp19.9023/Kd0.69963. P approximately0.3644 plus FF0.03175
SDK units; reported effort0.3850. This is not independent shaft torque and
does not prove current headroom or internal limiting.

## Predeclared Decision

Observed error reduction0.1967deg is below the0.25deg meaningful-improvement
criterion, inside the predeclared inconclusive0.10..0.25deg interval, and
the initial-state quality check also failed. Therefore this test does not
establish a repair or a strict causal gain effect. It also does not prove Kp
irrelevant or classify the arm as unable to execute ordinary motion.

End the one-candidate comparison here. No automatic higher gain, additional
compensation or repeated joint trial is authorized. Do not require exact
zero joint error as a proxy for task success, but do not declare whole-arm
Cartesian control ready from this single-joint test. The previously observed
Cartesian cross-motion remains unresolved and requires task-level acceptance.

## Current Runtime

Driver33316 keeps the new positive reference40.2933deg, actual39.2441deg;
J5 remains in the changed posture. Left is inactive/disabled and grippers
excluded. No descent, closure, visual servo or return was executed. This is
not a rollback or recommendation to deploy Kp20 permanently. The baseline
workspace remains intact; any rollback requires a separate supported low-pose
cold handover, not disabling the elevated arm. Model-only MoveIt was stopped.

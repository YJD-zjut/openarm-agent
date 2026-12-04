# J6 Manual Check and Bounded Diagnosis

## Scope and Runtime

CAN interfaces were initialized after USB reconnection. No robot driver was
started, no motor was enabled, and no gains or parameters were changed.
The disabled-state reader was stopped after the operator reported no binding.
Raw evidence: `logs/j6_manual_disabled_20261027_03.jsonl`.

At the analysis snapshot there were 346 samples, spanning -45.8231 to
+45.6701 degrees, with 17 samples above +39.7 degrees and no missing-feedback
events. Every accepted sample reported disabled state. The operator reported
smooth manual movement without binding. These results exclude a fixed hard
stop at +39.7 degrees in the manually tested configuration, not interference
in every arm configuration or accurate loaded shaft motion.

## Comparison With Existing Powered Trials

| Condition | Positive endpoint (rad) | Final reference error (deg) |
| --- | ---: | ---: |
| Kp 13.2, camera installed | 0.6925688563 | 1.74856 |
| Kp 14.52, camera installed | 0.6925688563 | 1.74856 |
| Kp 14.52, camera removed | 0.6929306682 | 1.72782 |

Sources: `logs/j6_direction_20261026_162236/analysis.json`,
`logs/j6_kp1452_positive_20261026_163850/comparison.json`, and
`logs/j6_camera_removed_direction_20261026_170607/comparison.json`.
The positive reference was 0.7230869001 rad. The gain comparison had different
actual starting positions; extra travel does not establish improved tracking.
Camera removal changed the endpoint by roughly one encoder tick. Bracket
removal was not confirmed. Each condition has only one trial.

The earlier negative segment reached 0.6837949187 rad against reference
0.6830319677 rad (error -0.04371 degrees), whereas positive tracking remained
short. Segment amplitudes and initial states differed; this is not a symmetric
controlled direction comparison.

## Supported Conclusions and Open Questions

- A gross fixed-angle mechanical block or encoder ceiling at 39.7 degrees is
  inconsistent with the disabled manual evidence.
- Existing encoding/mode readback matches the tested J6 SDK. Logged reported
  effort follows encoded PD commands, but is not independent shaft torque.
- Neither the tested Kp increase nor camera removal demonstrates a meaningful
  endpoint improvement. Do not keep escalating gains on this evidence.
- Loaded gravity/friction, configuration-dependent interference, internal
  motor current/firmware limits, and transmission effects remain unresolved.
  No single root cause has been established.
- Software FK remains a model-derived measure, not independent metrology.

## Minimal Next Test Proposal (Not Executed)

Do not repeat the existing raised-pose trial or alter parameters now. First
review a single alternate, low-load wrist configuration using the existing
retained Stage3 interface. It must have an already reviewed collision-free
approach and bounded command/actual separation for the other six joints.
If that prerequisite cannot be established, do not invent a new approach.

Only after operator approval, compare the same J6 absolute reference interval
with the existing configuration, unchanged gains and unchanged payload.
Record actual initial state, command, actual response, reported effort and
post-motion stability separately. Validate each endpoint independently; do not
use a successful round trip as proof. Stop progression on wrong direction,
stale feedback, excessive tracking error or continuing drift. Failure handling
must retain the existing bounded support target rather than disable motors
or reset references to actual feedback. No automatic next stage is approved.

Substantial improvement with changed load geometry would support a
load-dependent explanation; persistence would focus the next investigation on
the J6 motor/drive path. Neither outcome alone identifies friction versus
firmware limiting. No new controller, integral or compensation is proposed.

## Approved Low-Posture Test Results

The operator approved testing. A fresh read found all 16 motors responding
disabled. The same Kp14.52 library/config hashes were verified; right hardware
was initialized at actual position, left remained unconfigured and grippers
were excluded. The 14-second startup hold passed its existing feedback gates.
Evidence: `logs/stage3_recovery_hold_20261027_101835/result.json`.

The new `scripts/prepare_j6_low_load_plan.py` only listens to CAN and calls
model validity services; it does not publish motion or enable motors. It
checks actual/command initial state and prepares a bounded J6-only plan.
Both paths passed 486 model limit/collision checks using the recorded left
arm positions. Fingers and removed camera/bracket geometry were not newly
measured or independently validated by these model checks.

Execution reused `run_stage3_observation_restore_once.py` and the archived
sender. No gain, firmware, zero, URDF, integral or feedforward changes were
made. Controller activation was limited to joint-state broadcasting and the
existing right forward-position controller.

| Segment | J6 reference endpoint (rad) | Actual endpoint (rad) | Actual travel |
| --- | ---: | ---: | ---: |
| 14-second preparation | 0.6830319677 | 0.6372549020 | +43.9980 deg |
| 4-second positive segment | 0.7230869001 | 0.6666285191 | +1.68298 deg |

Each segment had 3 seconds of endpoint publication followed by 12 seconds
of observation/publication. Positive reference change was +2.29498 degrees;
final actual/reference error was 3.23483 degrees. Other joints changed at
most one encoder tick in that segment. The final five-second J6 span was
one tick, about 0.02186 degrees. After publisher exit, an additional passive
10-second observation received 2000 J6 samples: endpoint difference zero,
range one tick. This establishes no discernible drift in that interval,
not unlimited stopping/holding reliability.

Raw traces and plans:
`logs/j6_low_load_approach_20261027/` and
`logs/j6_low_load_positive_20261027/`.
The passive post-exit summary is saved separately; no raw post-exit capture
was written for that additional interval.

The low posture is not proven to have lower J6 gravity torque. It also changes
other joint geometry and has an unmatched actual starting angle, so this is
not an isolated causal load comparison. It proves substantial J6 motion is
possible and the incremental response is positive, while target tracking
remains deficient. The earlier 39.7-degree endpoint is not universal. The
result does not identify motor limiting versus friction or gravity demand.

No automatic next movement or return was executed. Driver PID9043 remains
active holding the last low-posture reference. The model-only process was
stopped. Do not interpret the motion helper's `completed=true` as accurate
arrival; the numeric feedback errors above are the arrival evidence.

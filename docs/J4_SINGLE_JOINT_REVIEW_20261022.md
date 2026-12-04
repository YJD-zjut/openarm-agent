# J4 Single-Joint Diagnostic Proposal

Original status: offline proposal. After separate operator approval, one live
trial was performed; see the result section below. No further execution is
authorized by this report. Control parameters remain unchanged.

## Purpose And Evidence

The captured Cartesian trial delivered correct host-echoed position targets
at about 100 Hz, with continuous motor feedback. J7 moved before J4; J4 first
crossed two encoder counts at about 6.105 s and 0.003 rad at about 6.160 s.
Its integral increased from about 0.350 to 0.650 Nm before the late movement.
This is consistent with a breakaway/load-control interaction but does not
uniquely prove stiction, firmware fault, mechanical binding or wrong gravity.

The proposed single diagnostic asks whether J4 has the same delayed response
when its reference is the ONLY intentionally changed joint reference. Other
joints remain actively supported, not disabled or mechanically immobilized.
Their actual motion must be monitored, since unchanged references do not
guarantee unchanged actual positions.

## Exact Command Semantics

Read fresh actual q and JTC reference r. Hold existing reference on J1/J2/J3/
J5/J6/J7. Set only target J4 = r4 + 0.006 rad (0.344 degrees).

This is an absolute JOINT reference increment, not a Cartesian IK experiment
and not the rejected Cartesian expression r + IK - actual. Non-J4 references
must not be reset to actual feedback. No original saved joint target is replayed.
The wrist orientation intentionally changes slightly; fixed orientation is NOT
promised for a J4-only test.

One trajectory: existing r at t=0, J4 target at t=2.5 s, same target at t=20 s;
zero endpoint velocities. Observe for 8 s, cancel the owned active goal, confirm
matching UUID/terminal CANCELED, then observe at least 10 s. No automatic reverse,
retry, longer hold or larger amplitude is authorized. An early successful or
aborted action is an exception to investigate, not proof of actual arrival.

## Offline Geometry And Support Accounting

`scripts/plan_j4_response_review.py` uses the last post-cancel feedback from
the captured run and preserves it unchanged. Generated evidence:
`logs/20261022_j4_only_offline_review_01.json`.

At that historical pose, sampled model TCP excursion is 2.516 mm and angular
excursion 0.366 degrees (including existing actual/reference differences).
Model endpoint delta XYZ is about [+2.512, -0.151, +0.010] mm. These are model
predictions, not independent physical kinematic verification or collision checks.
Before any live execution, recompute from fresh states and check the complete
robot's sampled collision path using the existing service and actual scene.

Historical J4 retained integral is 0.6601 Nm. Do not reset it, freeze it, unload
it or add another support term. If J4 remains stationary, its added PD position
term would reach 60 * 0.006 = 0.36 Nm. Cancel-to-measured-hold removes the current
position PD term; it preserves configured gravity and integral but not necessarily
the mechanical equilibrium. This potential removal has NOT been independently
validated for every stalled state, so neither the small command size nor the
previous quiet window establishes automatic stop safety.

Before a live test, review the current retained integral, gravity, reference/
actual gap and available load support. Support must not be falsely inferred
from obstacle clearance or a software flag. If adequate support/stop handling
cannot be established for the current condition, do not execute or switch off
the controller automatically. Do not require or claim an unverified fixture.

## Proposed Test Gates

These are a bounded diagnostic proposal, not a general hardware safety policy:

| Step | Measurement / condition | Outcome |
| --- | --- | --- |
| Preflight | Fresh source/receipt ages <=0.25 s; active JTC; no competing command source or active goal | Otherwise no command |
| Baseline | At least 2 s actual/reference/compensation data; joint span <=0.001 rad; reference-actual gap <=0.001 rad | Otherwise review current hold, do not reset it |
| Path | Joint margin >=0.02 rad; predicted TCP envelope <=6 mm, rotation <=1 degree; full-robot collision check | Otherwise no command |
| Capture | Passive TX/RX capture running before command; no reported drops | Missing data invalidates diagnosis |
| Isolation | Only J4 commanded; other actual joints remain within 0.001 rad of their pre-send states | Otherwise stop and label isolation failure |
| Motion guard | Actual J4 stays within 0.009 rad of its initial state; actual TCP <=6 mm and orientation <=1 degree | Exceedance requests owned stop handling |
| Direction guard | J4 reverse movement >2 position codes, sustained 0.1 s | Stop; no amplitude escalation |
| Response | Sustained movement >=2 position codes by 2 s; >=50% of intended J4 change by 5 s | Otherwise delayed/weak response, not arrival |
| Endpoint | Final 1 s median direction/gain, peak overshoot and joint span; do not use JTC success alone | Gain target 0.5-1.5, span <=0.001 rad |
| Exit | Own cancel acknowledgment, UUID and terminal status; actual/reference/compensation recorded throughout | Unknown status means stop unconfirmed |
| Post-stop | Continuous >=10 s, unchanged reference, existing task hold metrics and joint drift reported | Finite observation, not indefinite safety proof |

The thresholds use the recorded position LSB 25/65535 rad. Two codes are about
0.000763 rad, so single-code feedback jitter is not treated as reliable onset.
Do not widen criteria merely to produce a pass. Feedback loss or a process/
transport failure requires the reviewed existing operator intervention path;
no motor-off, controller switch or blind measured hold replacement is proposed.
If cancellation outcome is unknown, explicitly warn that a target may remain.

## Decision After This One Test

- J4-only still delayed with correct frames: localize to J4 motor/mechanical/
  load-support control behavior. Review physical free movement, available motor
  diagnostics and existing gravity/PD/integral interaction before selecting ONE
  bounded repair; do not add Cartesian compensation.
- J4-only responds promptly: simultaneous multi-joint motion and retained-state
  dependence remain candidates. One pass does not authorize visual servo or
  demonstrate direction/load/pose-independent repeatability.
- Other joints move or feedback/capture fails: inconclusive test; do not label
  J4 repaired or start a series automatically.

No gain, torque/integral limit, firmware, URDF, zero, TCP, calibration, Skill
Graph, ACT or visual-grasping changes are part of this proposal.

## Approved Single Trial Result

The operator subsequently approved execution. The existing bounded runner
gained the explicit `--j4-only-reviewed` mode using the same pure planning
function, not a new controller or stopping architecture. Passive capture is
mandatory in this mode. Response guards check other actual joints <=0.001 rad,
J4 actual departure <=0.009 rad and sustained reverse motion; the original
TCP/orientation envelope, freshness, ownership, collision and cancellation
checks remain in place. No Cartesian probe gate or legacy vision entry was
unlocked.

A live plan-only rehearsal passed. One live J4 goal then ran; no automatic
repeat, negative command or larger amplitude followed it.

Evidence:

- `logs/20261022_j4_only_preflight_01.jsonl`
- `logs/20261022_j4_only_01.jsonl`
- `logs/20261022_j4_only_01_can.log`
- `logs/20261022_j4_only_01_can_analysis.json`
- `logs/20261022_j4_only_01_motor_path.json`

At the fresh start, J4 actual/reference gap was zero; its initial retained
integral was 0.6601 Nm. Only J4 reference changed by +0.006 rad. Predicted
model TCP excursion was 2.266 mm and orientation excursion 0.336 degrees.

Observed response:

| Metric | Result |
| --- | --- |
| Requested J4 change | +0.006 rad / +0.3438 degrees |
| Actual final 1 s median change | +0.008392 rad / +0.4808 degrees |
| Gain and peak gain | 1.399 |
| Sustained two-code onset | 1.951 s |
| Sustained half-step response | 1.980 s |
| Endpoint error | +0.002392 rad / +0.1371 degrees |
| Final 1 s span | 0 rad at encoder resolution |
| Other joints maximum actual departure | 0.0003815 rad, one position code |
| J4 integral range | 0.5378 to 0.7074 Nm |

Isolation held. Response onset/time and gain fall within the provisional
diagnostic envelope, but the original 0.001 rad actual endpoint tolerance is
NOT met. Stability at an overshot position must not be called accurate arrival.
No saturation was observed. The overshoot remains just within the reviewed
0.009 rad actual departure bound; this bound was not widened.

For every joint, the response interval contains 800 command echoes and 800
motor feedback frames. Every plateau position target matches its intended
encoded target. J4 command median gap is 9.876 ms, maximum 16.549 ms; decoded
gains match the unchanged host values after quantization. All feedback status
nibbles are 1. This confirms the intended J4-only reference on the observed
host echo, not an independent firmware setpoint acknowledgment.

The owned action was canceled with matching UUID and terminal CANCELED (5).
Post-cancel continuous observation lasted 10.209 s: model-FK peak excursion
0.287 mm, fitted trend 0.000451 mm/s; task hold signal criteria pass. The runner
completed without an exception. No motor disable, controller switch, integral
reset, gain/cap change or calibration update was performed.

## Interpretation And Limited Next Work

J4 is not permanently unresponsive and its target is not lost at the sender.
This isolated trial responds earlier than the preceding Cartesian trial, but
also starts with a different retained integral/actual pose and removes the
other commanded joint motions. These simultaneous differences prevent a clean
causal claim that isolation alone fixes the delay or that integral alone is
the root cause. One sample does not establish repeatability.

The specific remaining behavior is delayed/breakaway-like movement followed
by position error while support compensation evolves. The most relevant
limited offline follow-up is the existing J4 PD/gravity/integral interaction
and state dependence, alongside motor/mechanical evidence. It is not another
Cartesian target offset or another global hand-eye/zero calibration. Any
parameter or compensation-policy change needs a separate, evidence-based
review of load support and stop behavior; none is deployed here.

Do not resume visual servo, automatically replay this joint target, scale
actions using 1/1.399, or declare reliable small-step control on this result.

Offline support-history replay and the two rejected standalone candidate
changes are documented in `docs/J4_TORQUE_HISTORY_20261022.md`. No candidate
was deployed and no new physical trial was performed for that analysis.

## Reverse-Direction Entry Prepared, Not Executed

The single-trial runner now also accepts the mutually exclusive explicit mode
`--j4-negative-reviewed`; execution remains opt-in and requires passive capture.
No new robot command was sent when adding this mode. Default behavior remains
plan-only. Positive J4 and Cartesian modes retain their previous defaults.

The pure planner accepts only signed 0.006 rad increments, preserves other
references and existing integral, and rejects unsupported amplitudes. The
reverse-motion guard now projects actual displacement onto the selected command
direction instead of assuming a positive target. The offline evaluator likewise
uses signed projection for onset, half-response and peak gain; a correct negative
movement must not be mislabeled as opposite motion or given zero peak gain.
Synthetic signed traces test those cases; they are not physical validation data.

`logs/20261022_j4_negative_offline_review_01.json` is generated from the last
post-cancel observation of the positive J4 trial, not from current live feedback.
It predicts a model TCP sweep of 2.289 mm and rotation of 0.344 degrees. It keeps
the recorded J4 integral of 0.5369 Nm. A stationary J4 would get a -0.36 Nm added
position-PD term at the endpoint; that is a relative term, NOT a guaranteed
negative net motor torque after gravity, retained integral and damping.

One further physical negative-direction trial requires operator confirmation,
fresh actual/reference/compensation checks and the existing full-robot collision
preflight. Never replay the historical absolute target in this JSON. Use the
same 8 s observation, owned cancellation, 10 s post-stop recording and reviewed
actual-motion limits. Stop after one result, even if weak or delayed; do not
unload the retained integral to make the command pass.

The test can expose direction/history dependence, but the positive and negative
runs have different retained states and slightly different poses. Do not infer
an identified friction model or a new safe gain from a single pair. Tracking
repair, repeatability and visual-servo readiness remain unresolved.

## Subsequently Approved Negative Trial

After separate operator confirmation, one negative J4-only trial was executed
with fresh feedback and the existing collision/ownership/freshness checks.
Only J4 reference changed by -0.006 rad, no controller or parameter changes.
No repetition or longer observation to force movement was attempted.

Evidence:

- `logs/20261022_j4_negative_01.jsonl`
- `logs/20261022_j4_negative_01_can.log`
- `logs/20261022_j4_negative_01_can_analysis.json`
- `logs/20261022_j4_negative_01_torque_history.json`

The 7.999 s response record shows zero J4 position-code change, both in the
ROS dynamic state and the recorded feedback. No sustained two-code onset or
half-step response was observed. Other joints stayed within one position code.
All captured plateau targets match the planned encoded targets; J4 has 800
command echoes and 800 feedback frames, median command interval 10.091 ms,
maximum 15.542 ms. Feedback status nibbles remain 1. Source feedback has no gap
over 15.1 ms. No sender-target or cadence defect was identified in this interval.

J4 retained integral starts at +0.5369 Nm and decreases to +0.0579 Nm while
actual position remains unchanged. Near the end, position PD is -0.3600 Nm,
model gravity about +0.2080 Nm, and reported total effort about -0.1162 Nm.
The host FF + calculated P/D is an estimate, not calibrated physical net torque.
Integral is still within caps. Native recorded-input helper reconstruction
matches this history with maximum error 0.000371 Nm.

The arithmetic confirms that retained positive support initially offsets much
of the negative command and unwinds at approximately -0.072 Nm/s once the
target is stationary. It does not prove that removing that support is safe,
or that all immobility is caused by integral rather than mechanical resistance,
true load mismatch or firmware dynamics. The negative run starts with a
different support state from the positive run; this is not a controlled
same-initial-state friction identification.

Owned cancellation was acknowledged with matching UUID and terminal CANCELED.
The measured hold reference remains unchanged across the subsequent 10.210 s
observation; model-FK excursion is 0.262 mm and trend 0.000589 mm/s. Task hold
signal metrics pass, not general stop safety. The program completed without
exception and passive capture terminated. Existing controller remains enabled.

This result rejects reliable bidirectional small-step response under the
current tested interface/state. Do not extend the goal duration, clear I,
increase amplitude/gains, or enable visual servo to hide the failed response.
The next repair review must address J4's retained-support/position-loop and
breakaway interaction with explicit support preservation, not another IK
mapping or absolute calibration change. No such runtime repair is deployed.

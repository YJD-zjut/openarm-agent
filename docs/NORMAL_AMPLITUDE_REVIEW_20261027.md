# Normal-Amplitude Motion Review

## Evidence Boundary

No robot motion, CAN query, controller/parameter change or hardware switch was
performed. The robot driver remains on J4 Kp58.08 with its last X-test target.
Only saved state/logs, existing IK/KDL and a model-only collision service were
used. The model-only process was stopped after checking.

Historical Stage3 ready and grab/lift actions support real normal-amplitude
motion, not just planning or return codes. However no reviewed record found
here establishes a fixed-orientation horizontal path longer than10mm with
complete actual feedback. The10/16 physical grasp template documents vertical
segments, not a longer horizontal trial. The10/23 ready execution actually
moved model TCP approximately[322,49,251]mm and J4 approximately50deg, but
ended with approximately103mm model target error under that old configuration.
The10/23 small ready departure was[-4.4,-7.5,-14.9]mm actual FK, also not a
horizontal straight line. Thus neither is permission to replay a longer
horizontal trajectory or proof of precision.

## New Candidate, Not Historically Executed

Prepared only one new30mm base+X path with fixed command orientation from the
last retained command in `logs/j4kp5808_x10mm_20261027/result.json`. It stays
within the broad coordinate region traversed by earlier ready/observation
work, but that bounding region is not a collision-free volume or proof of
physical clearance. No claim of an already validated30mm path is made.

Artifact: `logs/normal_horizontal_review_20261027.json`.
Planner: `scripts/plan_normal_horizontal_review.py`. It contains no actuator
publisher/action client or CAN transmission. The artifact explicitly sets
execution_allowed=false, requires fresh preflight and cannot be passed as a
larger distance to the existing2/10mm-only runner. That runner was not widened.

| Review item | Result |
| --- | --- |
| Command XYZ start/end | [0.239807,-0.178105,0.419302] -> [0.269807,-0.178105,0.419302] m |
| Requested command translation | +30mm X; fixed Y/Z/orientation |
| Command joint increments | [+11.430,-3.618,-10.570,-9.277,+1.189,+1.856,+5.546] deg |
| Spatial IK waypoints | 31, continuous seeds |
| Maximum adjacent joint increment | 0.0107004rad, below existing0.012rad bound |
| Model checks | 1320, no invalid samples |
| Scaled model gravity peaks | [4.846,1.559,2.731,1.369,0.050,0.018,0.012] nominal Nm |

Spatial sampling was refined from2mm to1mm after the2mm version failed the
unchanged adjacent-joint bound. No bound was increased and no motion occurred.
A separate offline list/array calculation error was fixed before the review
artifact was produced. Final numerical/model review passed.

Both retained-command and actual-origin translated joint scenarios were
checked, each with modeled fingers at both opening endpoints. These scenarios
are review cases, not commanded support offsets and not a proof of the full
tracking-error tube. Left pose is a prior same-session disabled snapshot.
Camera/mount geometry, real obstacle clearance and true kinematics remain
independently unverified. Model validity does not replace those limitations.

## Proposed Finite Physical Trial, Not Approved by This File

Keep the present gains, gravity scale/model/caps, sender and queue32 unchanged.
Do not switch libraries, raise Kp, add integral or use a displacement multiplier.
At execution time require fresh stable command/actual states, correct loaded
artifact, exclusive command ownership, enabled/fresh feedback and a new model
review from that actual start. Saved states are not executable preflight.

One candidate, at most two separately approved stages:

1. Move toward the20mm checkpoint over8seconds with smooth continuous path
   parameterization. Log crossing of10mm, then hold20mm for3seconds and stop
   progression for result review. Do not return to the start as an acceptance
   shortcut. Measure every joint, actual FK, command FK, reported effort,
   gravity feedforward, timing and drift.
2. Only after reviewing that endpoint and explicit operator confirmation,
   continue to the original30mm endpoint over4seconds. Hold10seconds, stop
   publishing and observe10seconds with driver support retained. No reverse,
   descent, gripper, visual servo or automatic next candidate.

Durations are a proposed normal-motion profile, not the old15.75second10mm
profile; therefore any result cannot isolate amplitude as the only variable.
Before execution, compute/review joint speed and command increments for the
time-parameterized curve, not just its spatial waypoints. This work has not
implemented a new live runner or overridden old runner restrictions.

## Acceptance and Failure Handling

Keep performance screening separate from safety. Existing task proposal
`config/magnetic_cube_task_acceptance.yaml` remains unchanged: response gain
0.5..1.5, repeat gain range<=0.3, hold radius1mm and hold trend0.05mm/s.
For a30mm coarse diagnostic this means measured X15..45mm as a provisional
amplitude screen, not acceptable assembly error. The existing lateral budget
max(0.5mm,0.5*distance) is also coarse, not a collision boundary or proof of
magnetic task accuracy. Report actual XYZ/orientation and initial states even
when a coarse metric passes. The old onset/response thresholds were defined
for another profile; record both ramp-relative and endpoint-relative response
times rather than claiming the same timing experiment.

Every intermediate target needs independent actual feedback evaluation.
No controller success or final return substitutes for it. Repeatability is
not established by a single forward trial; even a passing coarse screen does
not unlock ACT/visual servo or justify revising the failed10mm results.

Existing feedback-age0.2second, enabled-state, command ownership, model joint
limit and actual-command0.22rad guards must not be enlarged. Command/actual
corridors must be reviewed for this entire new path; the30mm proposal is not
authorization to enlarge an old test envelope. Wrong-direction motion,
unexpected controller command, stale/disabled feedback, corridor violation
or persistent drift stops progression; under-response remains a failed
performance result, never relabeled success by sending more distance.

The established sender stops target advancement and retains its last bounded
reference rather than disable a raised arm or reset support to actual. That
is not a certified fault-stop when feedback/transport fails. Emergency stop
and safe handover remain necessary; do not guarantee support from an offline
state machine. If the first stage is abnormal, preserve evidence and agree
the handover, not another automatic gain/amplitude escalation.

This is the finite end of amplitude selection: one proposed30mm candidate.
If it cannot be approved or executed predictably, return to the concrete
J2/J4 drive/load evidence rather than generating increasingly large paths.

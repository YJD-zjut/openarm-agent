# New J6 Contrast Posture Plan

User authorized generating a new path rather than restricting the choice to
historical routes. No physical execution was authorized by this planning step.
No motor commands, gain/FF changes, reference resets or driver switches were
performed. Fresh state was acquired by passive CAN reception only.

## Generated Candidate

Evidence: `logs/j6_new_posture_preview_20261027_1714/` snapshot, passive samples
and `model_preview.json`. Generator: `scripts/plan_j6_posture_contrast.py`.
This is a new single-joint-space path, not historical replay. Preview explicitly
has `execution_allowed=false` and lacks an executable trajectory contract.

- J5 reference increases0.35rad (20.05deg),1.327913rad endpoint.
- Other six references remain exactly unchanged, including J6 at0.726902rad.
- Candidate ramp8seconds, quintic peak speed0.08203rad/s.121 geometric samples.
- Current actual/reference starts and current disabled left-arm geometry were
  passively measured. Both right actual-offset and reference path scenarios,
  plus both modeled gripper opening endpoints, passed484 model validity checks.
- Predicted gravity FF stayed within existing caps. No limits were relaxed.
- Reference TCP model change[-39.50,+40.94,+9.20]mm. Sampled reference/actual-
  offset TCP heights0.4085..0.4258m. This does not model a table, cable tension,
  all real attachments or independently validated physical kinematics.
- J6 unscaled model gravity changes-0.0157 ->+0.0416 using reference joints;
  actual-offset scenario-0.0125 ->+0.0459. This predicts a load-direction contrast,
  not actual measured shaft torque or guaranteed pose-dependent improvement.

The initial state is saved and will expire as an execution basis. Continuous
reference does not imply actual J6 stays fixed when J5 changes load geometry.
The alternate actual-offset path is a conservative model scenario, not a bound
on real tracking uncertainty. No new collision scene geometry was fabricated.

## Finite Physical Proposal, Not Executed

Stage1, only after approval and fresh-state/clearance checks: execute this J5
transition with the existing interface, unchanged support parameters and
monitors. Hold and independently observe actual J5/J6 and all other joints,
with ten-second post-publisher monitoring. Record the actual endpoint and do
not immediately send another J6 probe. Stop progression on unstable feedback,
unexpected command, tracking-envelope violation or persistent drift. Retain
bounded reference support on failure; no automatic disable or return.

Stage2 requires separate endpoint review/approval: repeat an actual-relative
positive J6 target in the new measured posture, with other references held,
and compare to the saved original-posture result. Different actual starting
angles and load history must remain explicit. Improvement supports posture
dependence, not a specific friction/firmware diagnosis; persistence is also
not proof of a unique cause. No open-ended posture search or gain escalation.

## Verification

Six path-generator tests passed, including reference preservation, only-J5
mutation, bounded/nonfinite excursion rejection and no input mutation.
The model-only MoveIt process was stopped afterward. The existing hardware
driver remains on its previous J6 positive-test target; this preview did not
alter it. No visual servo, descent, closure or grasp was attempted.

# One J6 Stiffness Comparison Proposal

## Scope

Offline parameter/source review and arithmetic only. No hardware commands,
live parameter queries, driver stop, compilation/deployment or runtime changes.
This document proposes one candidate, not an automatic gain search. The active
driver remains the original sealed J4Kp58.08 workspace with J6Kp14.52.

## Parameter Evidence

The local model-specific DM-J4310-2EC V1.1 manual, pages5-7, describes MIT
packet Kp/Kd/position/velocity/feedforward separately from cascaded position-
speed mode. It requires nonzero damping for position control. Local copy:
`/home/yjd/openarm_official/website/static/file/hardware/specification/motor/dm4310.pdf`.
Thus motor KP_APR/KI_APR values are not interchangeable with transmitted MIT
Kp/Kd. This review does not establish the exact firmware-specific meaning of
OC_Value, IQ_c1 or KT_Value and does not propose writing them.

The manufacturer's delivered historical source has J6Kp5/Kd0.6. The current
tested candidate has nominal J6Kp14.52/Kd0.7 (encoded14.4078/0.69963).
The currently published OpenArm v1.0 configuration has J6Kp10/Kd0.6. Our
current value is therefore not below that public default. Those defaults
are not a validated precision configuration for this specific robot.

OpenArm's current FAQ explicitly connects low MIT PD gains to static
position error and recommends evaluating stiffness before more elaborate
compensation. This is general guidance, not proof of our root cause or
permission to copy parameters across hardware versions. Version2 documentation
is the website default; the version1 configuration was checked separately.

Sources inspected October27,2026:

- https://docs.openarm.dev/faq/
- https://docs.openarm.dev/api-reference/ros2/control/
- https://raw.githubusercontent.com/enactic/openarm_description/main/assets/robot/openarm_v1.0/config/arm/control_gains.yaml

## One Candidate and Explicit Hypothesis

Only J6 nominal Kp14.52 ->20.0; keep its Kd0.7 and every other gain, gravity
scale/cap/ramp, velocity command, support behavior, SDK, URDF and TCP unchanged.
This is a locally proposed hypothesis test, not a manufacturer-approved gain.
Protocol representability is not a physical safety guarantee.

Evidence: `logs/j6_positive5_from35_20261027_1726/kp20_counterfactual.json`.
The offline helper `scripts/review_j6_kp20_offline.py` pairs saved frames,
changes only the stiffness coefficient algebraically and never writes commands.

| Quantity | Value |
| --- | --- |
| Encoded Kp baseline / candidate | 14.4078 /19.9023 |
| Stiffness ratio | 1.3814 |
| Recorded baseline endpoint error | 1.24585deg |
| Extra P at that identical recorded state | 0.11947 SDK units |
| Recorded PD+FF / counterfactual at endpoint | 0.34548 /0.46495 SDK units |
| Extra P range across saved states | [-0.03144,0.17187] SDK units |
| Counterfactual total range across saved states | [-0.10264,0.65697] SDK units |
| Constant-required-P hypothesis endpoint error | 0.90190deg |
| Hypothesized error reduction | 0.34395deg |

These are fixed-state counterfactual calculations, not dynamics simulation,
physical torque limits, current headroom, heating prediction or certified
support continuity. Real states will change. The prediction assumes unchanged
effective opposing load/friction and can fail. Higher Kp with unchanged Kd
can alter stability, and an offset reference can change effort without a
position command step. Do not hot-change the raised arm's gain.

## Finite Preparation and Execution Stages

1. After approval, build/seal one independent candidate. Verify only the J6Kp
   literal differs; verify library/config/source provenance and offline tests.
   Do not overwrite or load over the running workspace.
2. Separately review return-low and cold handover with necessary physical
   support. Existing hardware deactivation disables motors: it is not a
   load-preserving gain switch. No such transition is approved by this document.
3. Start at measured current pose in the reviewed low configuration, then
   independently check14seconds of static holding before approach. Do not
   recreate old targets on enable. Keep all existing freshness, motor-state,
   startup-change and drift gates. Failure blocks progression.
4. Independently approve a freshly reviewed approach to the comparison posture.
   Preserve J5 and other reference goals used in the new wrist configuration.
   Establish the same encoded lower J6 reference34.98203deg and check actual
   feedback; do not force agreement by adding offsets or resetting support.
5. Only after endpoint review, send one eight-second J6 trajectory to the same
   encoded absolute positive endpoint40.29327deg, not a newly shifted goal.
   Other six references stay fixed. Independently record baseline, ramp,
   endpoint holding and at least10seconds after publishing ends. No automatic
   reverse, gain increment, vision or grasp sequence follows.

Same reference goals do not ensure identical actual starting states. Record
all seven actual states and load history. A mismatch above0.003rad on other
joint actual positions is a comparative quality warning, not permission to
reset references. If starting conditions differ materially, report that and
do not claim a strict gain-only causal comparison.

## Acceptance, Stop and Rollback

- Hypothesis support: final absolute J6 error improves by at least0.25deg
  (approximately11 position ticks) at the same endpoint, with settled feedback
  and no new oscillation. This is an engineering discrimination threshold,
  not assembly accuracy, a physical safety limit or proof of repeatability.
- The endpoint must remain stable for the full final5seconds and post-publisher
 10second window. Existing joint stability and motion-envelope protections
  remain unchanged. Record actual velocity/position histories, not just success.
- Improvement below0.10deg is not meaningful evidence of repair in this single
  comparison. Between0.10 and0.25deg or materially different initial states is
  inconclusive. Do not automatically try a higher gain in either case.
- Stale/disabled feedback, unexpected references, limit/collision violation,
  increasing oscillation, wrong-direction response or persistent motion block
  further progression. Existing sender cessation retains the last bounded
  reference; it is not proof of physical stop. Unexpected physical movement
  requires the operator's emergency-stop procedure and load support as needed.
- Rollback is a supported low-pose cold reload of the untouched baseline,
  never a raised-arm disable or hot library replacement. Retain failed logs.
- Even a successful result establishes only this joint/pose response. Whole-arm
  task movement and repeatability remain separate gates before visual servo.

## Verification Status

At proposal creation,14 offline tests passed:6 counterfactual/quantization/input
tests and8 decoder tests. The candidate was not built, loaded or run at that
point. Current reference and runtime parameters were unchanged by that review.

## Subsequently Approved Build, Not Deployment

The user then approved the independent build stage. Workspace
`generated/stage3_gravity_j6_kp20_20261027/` was created without modifying the
running baseline. All three packages built from a clean ROS-only underlay;
the hardware linked the candidate's own unchanged SDK static library.
Only the J6Kp literal differs in the complete source-file set. Configuration
files, gravity model/hash, other gains and Kd are unchanged. Source/config/
library hashes are sealed in `staging/manifest.json`.

New library SHA256:
`ef5b750e0ef526982d0f64d8a495ff91fd1dba8d69d04510b12ca7a664458005`.
One C++ gravity CTest and37 focused Python tests passed, including5 candidate
source/hash/config/link/installed-header checks. The original unused gripper
variable compiler warning remains unchanged; it was not part of this edit.

The running PID27848 still maps the baseline library from
`stage3_gravity_j4_kp5808_20261027`; no runtime gain, controller or target was
changed. Candidate build/status records explicitly mark it undeployed and
physical effect unverified. Build success does not approve hot switching,
motor activation or movement. A supported low-pose cold handover and separate
static-hold validation remain the next independently approved physical stage.

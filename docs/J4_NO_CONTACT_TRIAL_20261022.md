# Hanging, No-Contact Baseline And J4 Trial

The operator explicitly stated nobody was contacting the hanging arms and
requested continuation. No hand support or fixture force was introduced for
this session. The operator also reports no mechanical-structure problem;
that report is retained without pretending an independent mechanical inspection.
Do not use hand support as an automatic prerequisite for every unchanged,
unloaded hanging-pose observation or previously bounded small-step test.

## Scope

Original running controller and parameters retained. No drive switch, restart,
integral clear, gain/cap change, candidate deployment, calibration/URDF/TCP/zero
change or new absolute grasp-path command. First record a no-contact baseline,
then one previously reviewed J4 -0.006 rad trial with passive capture and full
preflight. No automatic reverse or repeat follows the result.

Evidence:

- `logs/20261022_no_contact_hanging_baseline_01.jsonl`
- `logs/20261022_no_contact_hanging_baseline_01_can.log`
- `logs/20261022_j4_negative_no_contact_03.jsonl`
- `logs/20261022_j4_negative_no_contact_03_can.log`
- `logs/20261022_j4_negative_no_contact_03_analysis.json`
- `logs/20261022_j4_negative_no_contact_03_torque_review.json`

## Baseline

10.200 s / 1,021 actual samples; no observed active goal, unchanged reference,
maximum per-joint span one position code. Model-FK maximum excursion 0.432 mm,
trend 0.000282 mm/s. Proposed task hold signal criteria pass, although the
historical 0.35 mm gate does not. J4 retained integral is -0.32837 Nm. This
finite stationary observation does not establish stability for all future
poses, loads or control changes.

## Single J4 Result

| Metric | Result |
| --- | --- |
| Reference increment | -0.006 rad / -0.3438 degrees |
| Initial actual-reference J4 gap | 0 |
| Final 1 s median actual increment | -0.006485 rad / -0.3716 degrees |
| Gain / peak gain | 1.081 / 1.144 |
| Sustained two-code onset | 2.117 s |
| Sustained half-response | 6.927 s |
| Endpoint error | -0.000485 rad; within existing 0.001 rad gate |
| Other-joint maximum departure | one position code |
| Final 1 s position span | 0 at encoder resolution |

Endpoint accuracy at the end is adequate for this particular joint screen,
but response time is not. A long stationary segment near -0.109 degrees is
followed around 6.9 s by the remainder of the movement. Do not claim success
solely because the final gain/endpoint passes. This timing is not suitable for
continuous local visual feedback or ACT execution.

J4 has 801 command echoes and 801 feedback frames during the response. Maximum
command gap is 16.581 ms, all sampled plateau targets match the expected code,
and feedback status is 1. Gross sender-target/cadence failure is not observed.
Reported effort and host estimates remain indirect motor telemetry, not an
independent calibrated torque measurement.

Initial J4 integral -0.3284 Nm accumulates to -0.6205 Nm before/around the late
movement, without reaching its 1.5 Nm cap. Model gravity remains below 0.196 Nm.
This is consistent with compensation building against a sticking/load threshold,
but does not uniquely prove friction or identify a safe replacement gain.

Owned cancellation is acknowledged with matching UUID and CANCELED. Subsequent
10.206 s: unchanged reference, model-FK maximum excursion 0.229 mm, trend
0.000271 mm/s. The task hold signal check passes under the operator-reported
no-contact condition. The original controller remains enabled with retained
compensation. This is not a general certified stop or precision-kinematics test.

## Consequences

- Do not attribute this response to the operator's hand; no contact was reported.
- Earlier supported trials remain force-confounded and should not be re-labeled
  as unloaded. Current and earlier runs also start from different retained
  states/poses, so causal gain comparisons are limited.
- No need to repeat the earlier photo/support questionnaire as a software gate.
  Real mechanics still cannot be independently certified from FK/telemetry.
- The confirmed-reversal candidate is identical to its disabled baseline on
  these fixed recorded inputs. It does not address the dominant same-direction
  torque buildup before delayed movement. Keep it undeployed.
- Stop further identical probes here. The remaining repair target is J4's
  low-speed motor/mechanical-load position-loop response, not global IK/camera
  calibration or an upper-level Cartesian correction factor.

The offline native replay fixture was corrected to initialize signed retained
integral (including negative histories) through its existing public-update
preload procedure. This only fixes analysis coverage; the real integral helper
and running control arithmetic were not modified.

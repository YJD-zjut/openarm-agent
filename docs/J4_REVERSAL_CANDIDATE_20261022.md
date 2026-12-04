# J4 Reversal Candidate: Offline Only, Not Approved For Deployment

## Scope

This follow-up implements a J4-only version of the previously existing offline
confirmed-reversal experiment. It does not modify the robot hardware header,
running controller, gains, integral cap, torque/slew caps, model, zero, TCP or
camera calibration. No new robot motion, parameter request or controller
restart is performed. It is not a new safety/stop architecture.

Files:

- `tests/offline_j4_reversal_candidate.hpp`: scalar J4 candidate, opt-in false
  by default; never included/installed/loaded by the robot driver.
- `tests/native_j4_candidate_replay.cpp`: fixed-recorded-input replay.
- `tests/test_offline_j4_reversal_candidate.cpp`: native numerical contract.
- `tests/test_j4_reversal_candidate.py`: native build and history regressions.
- `scripts/analyze_j4_torque_history.py`: optional `--candidate-native` review.
- `logs/20261022_j4_reversal_candidate_review_01.json`: four-trial review.

## Candidate Logic

Initialize with the recorded retained compensation, not zero. With the opt-in
off, reproduce existing J4 arithmetic (gain 12, cap 1.5 Nm, slew 0.4 Nm/s,
existing eligibility). With the opt-in on, confirm error opposite to current
integral for 0.5 s and above two position codes; then move that integral toward
zero at the existing slew bound. The accelerated branch never crosses zero
in one update. Ordinary eligible integral can subsequently grow in the other
direction. This changes effective unwinding speed; it is NOT unchanged behavior
merely because gain/cap/slew constants are unchanged.

Stale/nonfinite feedback or invalid dt holds current compensation and clears
reversal confirmation. Cancel-to-measured-reference with zero error retains
the then-current compensation. Switching the opt-in does not reset torque.
None of these numerical properties guarantees necessary physical support.
There is no integration into real hardware lifecycle/activation/deactivation.

## Verified Numerical Properties

- Disabled arithmetic matches the existing native helper on four recorded
  histories, including nonzero starting compensation.
- Enabled initial output equals the retained input exactly.
- Output stays within the existing magnitude/slew bounds.
- Measured-hold cancellation input does not erase candidate compensation.
- Positive/negative arithmetic, stale/nonfinite/dt faults, quiet-error hold and
  enable/disable behavior are covered by native tests.

All replays use the ORIGINAL recorded positions and targets. If compensation
changed on the robot, positions would change too. Therefore this is not a
closed-loop plant simulation, physical stability proof or improved-motion result.
No mechanical plant model has been independently identified.

## Blocking Finding

| Recorded input | Maximum candidate FF departure from actual recorded FF |
| --- | ---: |
| Cartesian 02 | 0.00063 Nm |
| Cartesian 03 | 0.513 Nm |
| J4 positive | 0.643 Nm |
| J4 negative | 0.461 Nm |

In the positive J4 fixed-input trace, candidate integral ends around -0.105 Nm
instead of recorded +0.538 Nm. In the negative trace, it ends around -0.402 Nm
instead of recorded +0.058 Nm. These are sizeable support changes, despite
continuous output and unchanged numerical bounds. Neither the logs nor the
numerical contract proves that these differences are safely removable load
support, or predicts the new position response.

Decision: DO NOT DEPLOY. `deployable`, `support_preservation_verified` and
`changed_motion_predicted` remain false in all outputs. Do not claim tracking
has been repaired; no post-fix real-robot performance has been acquired.

## Next Boundary

Further blind PI-policy variants are not justified by these logs. A safe
deployment decision needs independent evidence about J4's required holding
torque versus direction-dependent mechanical resistance, or a separately
reviewed physically supported experiment that bounds compensation changes.
Do not clear integral, force an enabled joint by hand, power off automatically,
or enlarge probe commands to obtain that evidence. Current software/FK
consistency is still not independent physical kinematic validation.

The candidate remains available as an isolated, reproducible experiment with
explicit limitations, not as an installed fix or an automatically enabled
option in the motion executor.

Verification: 91 related tests passed, including native candidate compilation,
disabled parity, history replay and numerical fault/continuity checks. This
result is not a motion-accuracy, mechanical-stability or hardware-safety pass.

Later evidence: the separately approved zero-initial-integral supported J4
comparison still responds late and only reaches roughly half of the command.
On those fixed recorded inputs this candidate is exactly identical to its
disabled baseline. It therefore cannot be a sufficient repair for the remaining
tracking defect. See `docs/J4_SUPPORTED_BASELINE_20261022.md`; no candidate was
deployed for that test.

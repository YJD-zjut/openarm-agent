# J6Kp20 Comparison Baseline

## Scope

After user approval, fresh low-pose feedback/command checks passed with the
new driver33316 and unchanged J6Kp20 candidate. Left hardware was configured
inactive to acquire fresh geometry, not enabled. The normal joint-state
broadcaster and right forward-position controller were loaded.

Initial plan to approach the lower comparison reference directly was reviewed
but not executed. Its path is retained at
`logs/j6kp20_comparison_approach_20261027_1747/`. To reduce direction-history
confounding, a revised preparation approaches the old positive reference,
then moves J6 downward to the lower comparison reference with other six
references fixed. This is baseline preparation, not the positive diagnostic.

Revised evidence: `logs/j6kp20_matched_baseline_approach_20261027_1748/`, including
plan, raw command/feedback, execution, `analysis.json` and `mit_analysis.json`.
The fresh preflight used by this revision is retained in the superseded
unexecuted review directory; executor independently rechecked state continuity.

## Review and Execution

1452 model samples passed for both actual/reference starts and both gripper
openings. Predicted gravity remained within unchanged caps. The three smooth
segments were14,21 and8seconds, retaining the0.15rad/s peak-velocity bound.
The final eight-second segment changed only J6 toward the old lower reference.
No gain, support reset, controller-stack change, visual servo, descent or
gripper command occurred. Sender completed without monitoring fault. All
three legs are preparatory; no subsequent positive probe was executed.

## Actual Endpoint and Holding

Post-publisher final two-second means:

- Actual J6:35.1132deg; encoded reference34.9602deg; error-0.1530deg.
- Lower reference is within one16-bit position tick of the old34.9820deg
  reference. Encoding/roundoff of a decoded reference can account for this
  one-tick difference; it is not a new geometric offset or relaxed limit.
- Final5second endpoint per-joint spans at most0.02186deg. Subsequent10second
  J6 position span zero at feedback resolution; XYZ spans[0.154,0.178,0.108]mm.
- Small post-window mean shifts[-0.0138,0.0009,-0.0123]mm do not establish
  independently measured physical position or certify long-term holding.

## Comparison Quality Warning

Despite the same other-joint reference goals, actual starting states differ
from the old J6Kp14.52 positive5degree test:

| Joint | New minus old actual baseline |
| --- | --- |
| J1 | -0.034deg |
| J2 | -1.553deg |
| J3 | 0.000deg |
| J4 | -2.164deg |
| J5 | -0.018deg |
| J6 | -0.197deg |
| J7 | +0.428deg |

The maximum other-joint difference0.03777rad exceeds the planned0.003rad
comparative-quality flag. This is not a safety-threshold waiver or evidence
that changing J6Kp caused other joints to move differently: the approach and
equilibrium histories differ. No support offset was added, and references were
not reset to force a match. Strict gain-only A/B inference is not justified.

The finite next positive test, if separately approved after fresh-state review,
can evaluate the new configuration at the same absolute endpoint40.2933deg.
It must be reported as a different-initial-state functional test, not a causal
gain improvement. Do not introduce compensations or an open-ended preparation
loop merely to make the baseline match. No automatic next action is approved.

## Runtime State

Right driver33316 holds the new lower reference in the changed J5 posture.
Left stays inactive/disabled, grippers excluded. Model-only MoveIt was stopped.
17 focused candidate/activation/path tests passed during preparation. Previous
build-only records remain historical; runtime status tracks this new baseline.

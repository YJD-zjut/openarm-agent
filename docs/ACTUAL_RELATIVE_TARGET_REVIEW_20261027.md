# Actual-Relative Target Review

## Scope

Entirely offline. No ROS/CAN transport, hardware parameters or controller
changes. Input is the saved reverse-test endpoint, not current robot feedback:
`logs/observation_x20mm_reverse_20261027_1636/execution.json` and
`mit_analysis_v2.json`. Last two seconds of endpoint observations define means.
Results: `actual_relative_target_review.json` in that directory.

The helper `scripts/review_actual_relative_targets_offline.py` uses the
existing continuous-seed IK, stock model and decoded unchanged Kp. Its output
has `execution_allowed=false`, no execution timing or collision approval.

## Geometric Comparison

Frame: `openarm_body_link0`. All XYZ below describe endpoint model FK relative
to saved actual starting TCP. They are not predicted physical displacements.
An actual-relative goal keeps the saved actual orientation; a reference-relative
goal keeps the reference orientation, which differs here by0.841deg.

| Requested X | Target convention | Endpoint relative to actual XYZ mm |
| --- | --- | --- |
| +20mm | Existing reference relative | [16.373,-2.126,2.731] |
| +20mm | Actual-relative absolute IK, seeded at actual | [20.000,0.000,0.000] |
| +20mm | Actual-relative goal, continuous from retained reference | [20.000,0.000,0.000] |
| +20mm | Legacy reference + actual IK - actual | [16.713,-2.397,2.720] |
| -20mm | Existing reference relative | [-23.627,-2.126,2.731] |
| -20mm | Actual-relative absolute IK, seeded at actual | [-20.000,0.000,0.000] |
| -20mm | Actual-relative goal, continuous from retained reference | [-20.000,0.000,0.000] |
| -20mm | Legacy reference + actual IK - actual | [-23.920,-1.852,2.793] |

Both actual-relative approaches meet the existing geometric IK tolerance in
this saved state; the redundant-joint endpoints differ because the IK seeds
and paths differ. Do not reintroduce the legacy added joint offset to preserve
support: it again corrupts TCP geometry.

## Reference Continuity Is Not Support Validation

The actual-seeded path starts at actual joints, not retained command. Writing
that first point directly would change a joint reference by up to1.553deg.
It would remove the corresponding existing P contribution. At unchanged
measured state, unchanged gravity/damping/velocity and encoded stiffness,
reset-to-actual changes the P terms approximately:

`[-0.558,-1.459,+0.738,-1.572,-0.020,+0.001,-0.021]` SDK units.

These are instantaneous accounting terms, not independently measured shaft
torques or a prediction of subsequent equilibrium. Do not reset to actual.

The reference-continuous option instead interpolates reference FK to the
actual-relative desired TCP, including the orientation discrepancy. Its first
joint command equals the retained reference exactly, with zero initial P
change. The largest adjacent joint change was0.005649rad (+20mm) and0.004328rad
(-20mm), below the unchanged0.012rad spatial increment bound. All sampled
joints satisfy model limits. This avoids a reference discontinuity, but does
not establish gravity support, motion tracking, speed safety or collision
clearance. As movement progresses, P/FF and real equilibrium may change.

Even an actual-relative request of zero displacement may move the reference
from an offset command toward actual and remove P support. A regression test
explicitly verifies this. No automatic zero-distance recentering is permitted.

## Conclusion and Finite Next Step

Two separate issues are established: existing reference-relative geometry does
not define the intended actual-relative action; and feedback still exhibits
residual tracking errors/history dependence. Fixing the former is not proof
that the latter is solved. No new compensation algorithm is justified here.

The next candidate, if separately approved, should keep the current control
stack/gains/gravity unchanged, define one horizontal goal from fresh actual
TCP, and construct the command path continuously from the retained reference.
Reuse existing path, gravity-cap, speed, collision and feedback checks; no
reset, additional torque, gain increase or full grasp sequence. Independently
check absolute final tracking error as well as actual displacement and
post-publisher holding. Start with one already reviewed amplitude, not a
larger displacement or universal response multiplier. Saved paths in this
report must never be sent without fresh-state generation and explicit approval.
Physical verification remains necessary; software FK is not external metrology.

## Verification

26 focused tests passed:7 new review tests (including zero-distance support
change),8 MIT decoder tests,3 existing review tests and8 path-sampling tests.
No new hardware experiment was run.

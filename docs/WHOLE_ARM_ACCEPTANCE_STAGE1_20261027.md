# Whole-Arm Acceptance Stage1

The user requested whole-arm acceptance. Work began with restoring the former
vertical observation reference before any actual-relative horizontal test.
Driver33316 remains the J6Kp20 candidate; other gains, FF shaping, geometry,
calibration and controller interface were not changed.

Fresh five-second passive right/left feedback and command checks passed. The
eight-second direct joint-space return to the saved observation reference
passed484 model validity checks and unchanged FF caps. Predicted peak joint
speed0.08547rad/s. The sender completed without a monitoring fault, followed
by endpoint holding and10seconds after publishing ended.

Evidence: `logs/whole_arm_observation_restore_kp20_20261027_1756/`, including
plan, preflight, raw CAN, execution, analysis and MIT analysis. Original
observation reference comes from the previously recorded top-down reference;
it was not replaced by a new assumed physical pose.

## Observed Model/Feedback Results

- Actual FK TCP[0.233007,-0.173145,0.417192]m.
- Actual minus planned FK target[3.114,4.881,-2.250]mm; norm6.212mm.
- Model orientation discrepancy1.901deg.
- Post-exit per-joint spans at most one tick0.02186deg.
- Post-exit XYZ spans[0.120,0.0004,0.089]mm; mean changes
  [-0.0046,0.00004,-0.0027]mm during the sampled window.

These quantities use encoder feedback/software FK, not independent physical
metrology, verified actual verticality or guaranteed long-term holding. Neither
sender completion nor these numbers establish overall acceptance. They are
not a matched-state gain comparison against earlier observation restorations.

## Stage2 Pending Independent Setup

No horizontal20mm movement, gripper action, task descent or grasp followed.
The current reference remains the observation target. Model-only MoveIt was
stopped. Runtime is not the earlier changed-J5 comparison posture anymore.

Before the separate horizontal stage, request operator confirmation of actual
downward tool orientation and an unobstructed air-motion area. Ask what
independent displacement recording is available: fixed ruler with side video,
external measurement equipment, or visual observation only. Install any ruler
outside the motion envelope only while the robot is stopped; no hand-held
measurement near the moving wrist.

The subsequent goal must be generated from fresh actual TCP +[20,0,0]mm in
`openarm_body_link0`, not from this plan's target or an old reference. Preserve
actual starting orientation as desired orientation, generate continuously
from retained reference and keep all current checks. Record actual joints,
raw command fields, actual displacement/cross-motion and post-publisher state.
If independent metric measurement is unavailable, label it feedback/model
diagnosis only, not passed physical accuracy acceptance. A video with an
off-plane ruler may support rough direction/cross-motion checks, not precise
millimetre claims without projection/measurement uncertainty.

No automatic repeat, return, gain update, support reset, descent, closure or
visual-servo sequence is authorized by completion of Stage1.

# Visual Grasp Calibration Data Audit - 2026-10-13

This audit is offline. No motion, calibration deployment or compensation change.
Reproduce: `/usr/bin/python3 scripts/audit_grasp_calibration_data.py`.
Machine-readable results: `logs/20261013_grasp_calibration_data_audit.json`.

## Data Inventory

| Batch | Data | Appropriate Use |
| --- | --- | --- |
| chest_d415_session_004 | 30 poses, RGB/depth, raw joints, board poses | Main historical batch; replay with explicit zero version |
| chest_d415_holdout_001 | 8 poses, RGB/depth, raw joints, board poses | Independent historical validation; do not fit on these |
| chest_d415_session_003 | 20 poses, raw joints and images | Earlier board attachment; do not assume same mount as session 004 |
| Oct 12 remounted board | 7 static poses, repeated observations and joints | Separate diagnostic batch; assumes unchanged attachment within these poses |
| July D415/D435 and pivot logs | Previous setup/tool configurations | Archive/reference only, not proof for current stock gripper/office |
| Oct 13 post-zero vertical checks | Joint/executor logs and qualitative user photographs | Control/model tracking and qualitative physical checks, not independent metric 6D observations |

All audited RGB/depth paths in eye-to-hand sample batches exist. The recent
30+8 batch has raw joints for every pose. Saved pre-zero FK matches the stock
chain recomputation to approximately 5e-13 maximum matrix-element error.
Board square length is 30 mm; this is not evidence of an incorrect board scale.

## Zero Versions and Replay

The main and remounted board batches predate today's encoder writes. Transform
old recorded joint coordinates into the new convention as `q_new = q_old - z`,
using the recorded motor-zero reference z, assuming no other unrecorded resets.
Never apply this remap to new live joint states: that would double-correct them.

| Joint | Additive Old-to-New Remap, Degrees | Source |
| --- | --- | --- |
| J4 | +4.229318 | j4_zero_session013 |
| J5 | +3.090298 | j5_auto_session004 |
| J6 | -1.200219 | wrist_auto_session009 |
| J7 | +0.862803 | wrist_auto_session009 |

Replay fixed these recorded changes and refitted only camera/board transforms.
It did not learn more joint offsets, deploy a transform or modify original data.

| Evaluation | Before Replay | After Zero Remap |
| --- | --- | --- |
| Historical 8-pose heldout mean closure translation | 9.225 mm | 7.727 mm |
| Historical heldout maximum closure translation | 15.187 mm | 12.927 mm |
| Historical heldout mean closure rotation | 2.271 deg | 2.195 deg |
| Remount 7-pose leave-one-out mean translation | 12.204 mm | 9.427 mm |
| Remount leave-one-out maximum translation | 20.115 mm | 15.924 mm |

These are board/robot chain closure residuals, not directly measured grasp-center
error. Improvement supports partial benefit from zero correction, not accurate
physical grasping or a uniquely identified remaining fault. Fits assume a fixed
camera and rigid unchanged board mount within each batch; tape slip remains an
unverified alternative cause. Reprojection stability alone does not prove rigidity.

## Unresolved Constraints

- Runtime `config/calibration.yaml` still points to the Oct 8 session004
  candidate. Its physical accuracy after zero changes has not been validated.
  Historical replay is not approval to deploy a new camera transform.
- `config/task_aware_grasp.yaml` has `tcp_to_grasp_center_m: null` and
  `grasp_center_verified: false`. Actual stock-finger contact center has not
  been independently established. CAD hand-to-TCP translation 67 mm is not a
  measured cube grasp center. July custom-tool pivot estimates are not reusable
  as current stock-gripper calibration.
- J1 zero is confounded with camera extrinsic; J7 zero with unknown board mount.
  Allowing every joint/camera/tool parameter to float does not resolve them.
  Fix mechanical/external references and model conventions before identifying
  additional parameters. A mount transform estimated from a board is not the
  gripper contact-center transform.
- New motor-zero writes have fresh encoder confirmations but no independent
  post-zero multi-pose board observations. Mechanical stop repeatability does
  not independently establish CAD zero or current physical alignment.

## Minimal Next Experiment

1. Freeze current encoder zeros/model version. Use a rigid repeatable board
   fixture attached to a documented tool frame, with no sliding or flexing tape
   interface. Record fixture/board version, stock gripper and camera mounting.
2. Start with a small post-zero pilot: approximately 8-12 diverse static poses
   for fitting camera/board transforms and 4-6 untouched poses for validation.
   Vary position and at least two rotation axes. Capture repeated frames plus
   original image, camera timestamp, joints/state timestamp and model version.
   Include a return-to-start pose to test repeatability before collecting more.
   Keep remaining joint offsets fixed during this pilot. Stop if within-pose
   stability or return checks fail; more identical samples will not fix it.
3. Inspect heldout closure residuals. Only if those remain poor use independently
   measured references to disambiguate remaining joint/tool/camera errors; do
   not fit all offsets unconstrained or write photo-derived angle corrections.
4. Independently identify the stock gripper's actual contact center using a
   known 50 mm cube and a rigid, documented geometric reference/fixture. Verify
   the contact-center transform at different tool orientations and openings;
   neither a board mount nor the fingertip extent alone establishes this.
5. Test separate cube locations not used for calibration. Log independent
   grip-center-to-cube-center error and clearance at pregrasp before descending.
   Define metric acceptance from actual opening/contact tolerance; do not use
   encoder/FK arrival or 'looks vertical' as physical grasp acceptance.

This protocol does not require unique semantic cube faces, a new YOLO training
run, or immediate Local ATTACH policy development. The present blocker is the
metric coordinate/contact-center chain, not detecting that a red cube exists.

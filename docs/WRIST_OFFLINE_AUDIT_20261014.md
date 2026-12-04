# Wrist Calibration Offline Audit - 2026-10-14

Camera: D435 `216322071123`, mounted on the stock right gripper.
Training: session_002, 30 poses after the bracket was secured.
Independent validation: validation_001, five distinct poses and three static repeats.
The first collection, during which the camera bracket shifted, is excluded.

This audit reads saved images, joint states and models. It does not access the
robot or deploy calibration, change motor zeros or modify source observations.

## Results

| Check | Result | Interpretation |
| --- | --- | --- |
| Saved TCP vs current collector Xacro, stock URDF and payload URDF | Maximum matrix-element difference 4.99e-13 over all 38 samples | Software FK and tool frames agree on this data; physical model accuracy remains unverified. |
| Training RGB re-detection | 30/30, median saved-pose reprojection RMS 0.80 px, max 0.90 px | Recorded board poses are consistent with the visible corners. |
| Validation RGB re-detection | 8/8, median RMS 0.87 px, max 0.91 px | No gross image detection or board-coordinate inconsistency. |
| Static repeat, validation samples 6-8 | Maximum change 0.17 mm / 0.044 degrees from sample 6 | Within-pose random variation is much smaller than cross-pose residuals. |
| Original full-data fit | Mean 9.89 mm / 1.18 degrees; max 20.09 mm / 2.53 degrees | A single fixed transform does not explain all training poses to millimeter precision. |
| Independent first five validation poses | Mean 11.17 mm / 1.22 degrees; max 14.31 mm / 1.83 degrees | The remaining error occurs outside the fitting data too. |
| Transform-only fit with explicit 5 mm / 1 degree residual scales | Training mean 9.54 mm; validation mean 10.39 mm | Changing numerical weights provides little improvement; it does not resolve the discrepancy. |

The validation values above are closure errors against the board pose inferred
from training, not independently measured absolute robot position accuracy.

## Coordinate Convention

The recorded board poses use an upward board Y axis. The modern OpenCV replay
uses downward board Y. Projecting modern object points directly through the
recorded pose incorrectly produces about 104 px error in the first image.
Converting the board points with `y_recorded = board_height - y_modern` reduces
that image's error to 0.81 px and gives subpixel RMS across all 38 images.
The same convention conversion is used throughout each batch. Original poses
are preserved. This replay-version difference is not evidence that the original
hand-eye calibration used inconsistent board frames.

## Remaining Uncertainty

- Position residuals correlate with several joints, notably J6/J7 in some axes.
  These poses change multiple joints together; correlation cannot locate a bad
  joint, determine its zero offset, or separate flex from kinematic error.
- The gravity program writes joint state every 100 ms, but `recorded_at` has
  one-second resolution. The collector reads FK state and provenance in two
  separate file reads. Precise frame/state pairing cannot be reconstructed from
  this batch; no timing fault has been proven by this audit.
- Small corner reprojection RMS does not independently validate printed board
  dimensions, board flatness, intrinsics or installation rigidity under load.
- The attempted return pose, validation sample 5, differs from sample 1 by
  about 72 mm and 16.7 degrees. It cannot establish same-pose return repeatability.
- Adding payload changed mass/inertia only in the models checked; it did not
  change their kinematic transforms. Load-dependent physical deflection is
  still possible.

## Decision And Next Check

Keep the full-data hand-eye transform as a candidate. Its present independent
error does not support using it alone for a millimeter-accurate grasp command.
Do not infer or apply joint-zero corrections from these correlations.

Next, independently observe a rigid gripper reference from the wrist camera
while changing arm posture. A reference on the fixed gripper housing, with
unchanged finger opening, tests whether the camera moves relative to the tool
without relying on robot FK. Use a visible fiducial if the housing has no
repeatably measurable features. Stable camera/tool geometry then supports a
controlled joint-motion check with synchronized state/frame records. For grasp
development, the actual contact-center reference and local visual feedback
remain necessary even with improved hand-eye calibration.

## Reproduction

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/home/yjd/miniforge3/envs/lerobot-py312/bin/python -I \
  /home/yjd/openarm_skill_graph_demo/scripts/audit_wrist_calibration_offline.py
```

`-I` keeps ROS Python 3.10 dependency paths out of the Python 3.12 OpenCV/NumPy
process. The Xacro subprocess uses the sourced ROS environment. XML models are
parsed using the standard XML parser, avoiding the legacy URDF parser's Unicode
encoding-declaration error. The diagnostic uses modern OpenCV board detection.

Full per-image errors, joint correlations, model consistency and numerical
sensitivity results: `logs/20261014_wrist_offline_audit.json`.

## Capture Timing Follow-Up

Inspection found that the old collector checked two joint states before fresh
frame acquisition, but did not check movement during frame acquisition and board
detection. It also read the state once for TCP calculation and again for joint
provenance. The FK audit shows these separate reads agree in this recorded batch;
it does not prove exposure/state synchronization or rule out movement in between.

The collector now samples a stationary joint-state window before capture and
checks it again after detection, including a further 120 ms observation. It rejects
stale state files (default 300 ms), nonupdating writers, missing joints and joint
motion above the configured peak-to-peak limit over the observed window. TCP and
joint provenance are produced from the same snapshot nearest the frame's host
receipt time. Snapshot file time is read with `fstat` on the same open file used
for YAML parsing, so a writer's atomic rename cannot mix file content and mtime.

Every new sample records camera frame numbers, raw color/depth timestamps and
domains, host receipt times, selected state metadata and the surrounding joint
snapshots. Frames are freshly acquired even if `--save-settle-sec` is zero.
The existing default sample timestamp remains the camera timestamp.

This is a static-capture consistency guard, not exact exposure/encoder time
synchronization. Host receipt is not exposure time; filesystem write time is not
motor acquisition time. New samples explicitly record
`exact_exposure_state_sync_verified: false`. ROS fallback collection is separately
labelled as pairing-unverified. No motor controller or gravity program is changed.

Nine hardware-free tests passed, including movement followed by return, stale or
nonupdating state, missing/nonfinite joints, rejecting movement after image capture
before files are saved, and using one snapshot for both FK and provenance. New
guard behavior has not yet been validated on hardware. The next acquisition should
be a small independent validation session, not another full thirty-pose collection.

```bash
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
/usr/bin/python3 /home/yjd/openarm_skill_graph_demo/tests/test_calibration_sample_timing.py
```

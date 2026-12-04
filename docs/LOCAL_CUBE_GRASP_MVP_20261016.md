# Local Cube Grasp MVP - 2026-10-16

## 2026-10-22 Priority Update

The current first baseline is fixed-supply magnetic assembly, not precision
automatic visual acquisition. See MAGNETIC_TASK_ACCEPTANCE_20261022.md and
MAGNETIC_ASSEMBLY_BASELINE_20261022.md. Preserve all vision/calibration and actual
grasp evidence below. Do not treat submillimetre absolute accuracy or the old
0.35mm single-frame feedback criterion as universal task prerequisites. Local
response, bounded stop behavior and physical clearances still require the
separately approved finite validation. No execution is authorized by this note.
Earlier status sections below are dated history, not proof of current readiness.

## Current Entry Procedure: Programmed Standard Top-Down Grasp

The user's latest instruction supersedes the MANUAL TELEOP teaching prerequisite
below. Do not require Leader-Follower operation or physically dragging the arm to
establish the grasp. Use manually specified table/cube geometry, generate fixed
top-down Cartesian targets and plan through the existing ROS/IK/controller stack.
Earlier manual-reference capture tools remain available but do not define the
current motion commissioning procedure.

`config/standard_top_down_grasp.yaml` deliberately leaves table height, cube XY,
table extent/thickness, actual contact-center offset, tool envelope and workspace
unset. Do not replace these with unverified historical measurements. The stock
model suggests approach +TCP-Z and closing TCP-Y; actual tool orientation must
still be checked at safe height. The measured contact offset is task geometry,
not a modification to the global robot TCP.

`scripts/standard_top_down_grasp.py` generates Observation, Pre-grasp, Grasp and
Lift targets using the existing `desired_tcp_pose_for_grasp` helper and subdivides
the three vertical segments. It checks conservative tool-envelope/table clearance
and configured TCP workspace. These geometry checks do not claim full-arm swept
collision checking, IK feasibility, physical accuracy or execution authorization.
The optional `--plan-observation` calls `safe_move_to_pose.py --plan-only` with
fixed orientation. It does not start controllers, execute motion or plan the
final descent. Existing MoveIt/RViz must have a reviewed table/tool scene; table
dimensions in this config are NOT automatically inserted into that scene.

Commission in this order:

1. Supply measured geometry, generate a new candidate JSON and inspect all four
   targets. Review the stock tool frame and measured jaw-contact offset.
2. Use existing MoveIt/RViz to plan the observation approach. Check the full robot
   path, self/table/camera/cable clearance, fixed target orientation and IK.
   RViz review is not yet performed by the offline generator.
3. With no cube, execute only a separately reviewed safe-height plan via the
   existing saved-plan executor after a supported gravity-to-JTC hold handoff.
   Verify actual feedback, physical orientation and table margin. Save logs and
   actual joints/TCP. The new generator has no execution option.
4. Stop and hold at validated observation. User puts a cube at the specified
   location, leaves the robot area, then explicitly confirms the next stage.
5. Separately plan and approve the observation-to-pregrasp segment, then inspect
   real jaw/cube alignment. Bounded TCP corrections require fresh feedback and
   rechecking; update the candidate template, not the robot's global calibration.
6. Only after physical clearance/alignment checks, approve individual low-speed
   descent segments, slow gripper closure and a separate lift. Replan each path
   with continuous seed and collision checks; endpoint IK alone is insufficient.
7. Log real success, each key actual joint/TCP state, gripper commands/results,
   physical inspection and executor traces. Promote a candidate to a validated
   Standard Top-down Grasp only after actual centered stable success. No one-shot
   grasp execution is part of commissioning.
8. Return the cube and arm to matching observation conditions; capture the wrist
   reference image/top center. Future XY alignment rebases relative descent/lift
   offsets from fresh settled actual observation, not absolute joint playback.
   `from_actual_observation` implements geometry-only rebasing, rejects Z/rotation
   changes and leaves collision/physical approval required again.

Status: geometry generator and observation plan-only adapter implemented;
measured inputs, MoveIt/RViz review, hardware safe-height motion, physical grasp,
controller handoff and validated template/reference are pending. No precision
hand-eye, zero, URDF, Skill Graph, Task-aware Grasp Planner or ACT changes.

### No-Table Air Preview

User requested planning before replacing the table. Historical
`config/calibration.yaml` contains centroid table Z 0.304814 m and a tilted
plane; use as historical reference, not as a newly validated flat tabletop.
`scripts/plan_top_down_air_preview.py` reads fresh static right-arm feedback,
uses existing `SerialChainKinematics` and bounded numerical IK, and saves
`logs/20261016_top_down_air_preview_01.json` as a non-executable kinematic
artifact. It deliberately does not satisfy the saved-plan executor input schema.

Path: lift current orientation to TCP Z 0.52 m; translate at high Z to XY
(0.18,-0.22) m; turn to one fixed downward pose; Observation Z 0.48 m;
Pre-grasp-air Z 0.44 m; lower-air-stop Z 0.40 m; lift to Z 0.48 m. Fixed jaw
closing direction is base XY yaw 45 degrees, selected for this reachable model
path. It is not adjusted during descent/lift. Initial lifting/reorientation is
NOT itself a demonstrated collision-safe route.

All sampled IK points passed 1 mm / 0.5 degree residual gates, 0.06 rad joint
limit margin and 0.08 rad adjacent-solution limit. Actual maximum neighboring
joint difference was 0.018864 rad. These are numerical model checks, not physical
accuracy or collision evidence. No physical motion or gripper command was sent.
The contact-center offset remains unknown; the lowest target is an air TCP
stop, NOT a cube grasp pose. Camera/bracket/cables and full-arm swept collisions
remain unchecked.

`scripts/preview_top_down_air_rviz.py` animates this artifact in an isolated
`/top_down_air_preview` namespace with `preview/` TF prefix. It starts only a
robot-state publisher and RViz, has no CAN/controller action clients, and does
not switch the active gravity controller. Preview left joints are zero display
placeholders, not measured collision state. The preview uses the stock geometry
without a verified camera collision model. Review and full collision-aware
planning remain necessary before real staged movement.

User reviewed the first animation and requested a near-horizontal upper arm.
The revised preview `logs/20261016_top_down_air_compact_01.json` uses
`--compact-work-segment`: TCP XY (0.25,-0.22) m, observation Z 0.42 m,
pregrasp-air 0.40 m, lower-air-stop 0.39 m, lift 0.42 m, same fixed downward
orientation. Upper-arm tilt, measured in the MODEL between link2 and link4
origins, ranges from 2.96 to 9.62 degrees relative to horizontal. Model IK and
continuity checks pass. This is not a physical angle measurement. To avoid
presenting an awkward initial approach as the desired grasp, this animation
shows ONLY the work segment. Approach from the current real robot pose is
explicitly unplanned and must be planned separately before physical execution.

The user clarified the desired posture: upper arm DOWN, forearm FORWARD and
approximately horizontal, gripper DOWN (human typing posture). This supersedes
the earlier upper-arm-horizontal preference. `--typing-posture` generates
`logs/20261016_top_down_typing_posture_01.json`, with fixed jaw direction selected
once for this posture. Model upper-arm deviation from down is 1.48-2.03 degrees;
forearm tilt from horizontal is -0.02 to 5.20 degrees across the work animation.
TCP XY is approximately (0.185,-0.159) m, Z 0.294 -> 0.284 -> 0.274 -> 0.294 m.
This is a TABLE-FREE posture demonstration: those TCP heights are below the
historical tabletop reference, so it cannot be used unchanged when the table
is replaced. Contact geometry and current table must be checked before choosing
a table-compatible observation/grasp height; a comfortable arm posture alone
does not authorize descent. No real motion or approach from actual state is
planned or executed by this preview. Original preview artifacts are retained.

### Raised Observation Hardware Check

After the user confirmed power restart/support, old gravity compensation was
stopped and both CAN buses returned 8/8 healthy state-query responses. Existing
ROS JTC bringup retained measured positions without return-to-zero. With the
user authorizing motion and confirming the table remained absent, a separately
planned MoveIt approach was executed in 16 seconds to the typing observation.
That first move was held but did NOT pass the 3 mm FK feedback arrival gate
(4.15 mm requested-position error); no descent or closure followed.

User then requested a table-compatible higher posture. Directly raising the
typing posture at unchanged orientation hit wrist constraints; rejected IK
candidates were not executed. A new fixed downward pose was chosen with TCP
target (0.23,-0.18,0.42) m and fixed closing-axis yaw -60 degrees. This was a
one-time observation-pose selection, before establishing any visual reference,
not an automatic yaw alignment policy. Its upper arm is substantially raised;
the exact typing posture cannot be assumed at the higher target.

`logs/20261016_raised_observation_moveit_01.json` passed model-scene planning,
then was executed in 16 seconds, with logs at
`logs/20261016_raised_observation_execution_01.json`. Stable arrival passed:
requested FK position error 1.19 mm, tracking position error 1.77 mm and tracking
rotation error 0.35 degrees. These are feedback/model checks, not independent
physical accuracy measurements. Gravity feedforward saturation warnings occurred
during motion; no limits, zeros, URDF or TCP were changed. Real finger clearance,
verticality, contact-center offset and table replacement still need physical
checks. No descent, gripper motion or actual grasp has been executed in this
commissioning session, and this observation must not yet be called a validated
Standard Top-down Grasp.

## Decision

Pause precision hand-eye calibration and robot kinematic parameter adjustment.
Physical kinematic accuracy remains UNVERIFIED and is NOT ruled out as an error
source. Do not change motor zeros, URDF transforms, TCP or existing extrinsics.
Preserve original recordings and candidate configurations. No candidate becomes
an active calibration as a consequence of this document.

Snapshot: `backups/calibration_freeze_20261016_105421/` contains the raw
calibration data, original configurations, generated models, relevant audit
artifacts and capture/alignment scripts. All 1,031 archived files were read back
and SHA-256 checked against `manifest.json`. Active console logs were excluded.
The snapshot is a backup, not a replacement for the source data.

Priority: a repeatable stock-gripper grasp of one 50 mm red magnetic cube.
User has physically confirmed stable vertical, downward-facing, two-side pinch
grasping of the 50 mm cube. Accept that grasp feasibility result; do not develop
or request validation of alternative grasp orientations. Still record the actual
successful configuration and matching reference rather than substituting the
current unrelated robot pose. This MVP holds the taught full orientation fixed,
including yaw. No automatic yaw adjustment. Restore task-conditioned yaw planning
only after repeated XY alignment and safe grasp success at different positions.
First implementation milestone: wrist-image XY alignment at a demonstrated safe
observation pose, with fixed orientation and height. No automated descent,
gripper closure or lift in that milestone.

## Evidence And Open Questions

- The stock right gripper and D435 serial 216322071123 are the current hardware.
  Chest D415 serial 035622061159 provides coarse acquisition only.
- Static wrist board measurements repeat within about 0.25 mm in today's test;
  this is repeatability, not independently measured absolute accuracy.
- Today's first five distinct poses have 9.77 mm mean board-position scatter
  about their estimated mean and 30.33 mm maximum pairwise discrepancy using
  the original candidate extrinsic.
- Independent re-detection and PnP refinement improve image reprojection but do
  not remove approximately 30 mm cross-pose discrepancy.
- A shared camera-transform refit with separate old/new board poses still has
  about 10.93 mm mean position residual on today's seven distinct fitting poses.
  These are fitting residuals, not held-out accuracy.
- Gravity and ROS arm read paths use motor position feedback. Reviewed capture
  code does not add an arm zero offset or sign conversion. Recomputed FK agrees
  with all thirteen saved TCP records. This establishes software consistency,
  not physical model accuracy.
- User confirms board grid dimensions. Physical flatness, intrinsics accuracy,
  load-dependent deflection and actual kinematic accuracy remain unresolved.
- Fixed-camera board translation measured 47.02 mm outward and 49.96 mm back
  for nominal 50 mm manual movements. Manual return differed by 4.28 mm and
  0.67 degrees. This is a coarse scale check, not precision ground truth.
- Today's samples 1-10 share a fixed board. Samples 11-13 intentionally change
  the board pose and must not be included in a single fixed-board fit.
- Real jaw contact center, top-face detection, usable jaw aperture and a safe
  successful descent have NOT yet been demonstrated for this MVP.

## Minimal File Changes

| File | Scope |
| --- | --- |
| `scripts/record_live_state_teaching_point.py` | Reuse joint snapshot logic with fresh-state/static checks and a NEW output path. Record observation and descent waypoints, gripper state, timestamps and physical approval. A handful of endpoints alone is not a verified trajectory. |
| `scripts/record_wrist_grasp_reference.py` (new) | Save raw wrist RGB, ROI, confirmed top-face polygon/center, camera serial/stream, joints, computed TCP, gripper opening, observation height/orientation and the successful-grasp teaching-session ID. Distinguish modeled pose from physical validation. |
| `src/perception/cube_top_face_detector.py` (new) | Reuse red segmentation as ROI proposal; estimate the visible TOP face and polygon center. Reject merged cubes, side-face ambiguity, clipping and occlusion. Initially permit operator-confirmed polygon. Whole red blob or YOLO box center is not the top center. |
| `scripts/online_wrist_pixel_tcp_calibration.py` | Reuse capture/motion/fitting flow; require current reference and serial. Probe both signs of X/Y, reacquire after settling, log actual joint feedback and measured image change. Reject unsuccessful execution rather than accepting a nonzero process result because FK moved. Write a NEW mapping file. |
| `src/alignment/pixel_tcp_calibration.py` | Reuse least-squares fit; add motion-design rank, finite-data, residual, conditioning and independent probe checks. Keep measured joint/FK motion, commanded motion and visual response distinct. |
| `src/alignment/local_visual_servo.py` | Make sign convention explicit; enforce cumulative displacement/path budget and invalid-input handling. Retain persistent state across steps. |
| `scripts/run_wrist_visual_servo_step.py` | Reuse camera and jog adapter; replace clicks with validated top-face detection, load taught target, explicit dry-run/arming, persistent loop state and fresh before/after feedback. No image-center default or automatic grasp transition. |
| `scripts/jog_tcp_target.py` | Review and reuse IK/JTC execution. Add missing feedback/pose-envelope checks only where needed; avoid changing the overall control stack. Existing caller's low orientation weight and 12 mm TCP tolerance cannot simply be accepted for tiny probes. |
| `config/local_cube_grasp_mvp.yaml` (new) | Reference/mapping paths, current camera serial, explicit XY frame, observation envelope, detector gates, motion limits, timeouts and alignment-only stage. Never overwrite legacy `local_alignment.yaml`. |

Existing chest detection remains the coarse acquisition source. No new global
grasp network, full Skill Graph refactor or ACT integration is needed here.
Old wrist scripts default to serial 236422071100; a legacy mapping is not valid
for this camera installation. Require matching reference/mapping provenance.

## Execution Steps And Acceptance

1. **Teach a real successful grasp.** Under manual guidance establish open-jaw
   safe observation, descent approach, contact-center grasp and lift clearance.
   Record actual joints and intermediate waypoints. Verify the cube is centered
   between contacts and held stably. Demonstrate approach/return without an
   unsupported controller handoff. Save in a new teaching session.
2. **Capture the observation reference.** With the cube at the demonstrated
   position and jaws in the same opening, return to the demonstrated safe height
   and orientation. Confirm top-face polygon and save its center with raw RGB.
   The reference pixel need not be the image center or projected model TCP.
3. **Check perception without moving.** Detect the same top face across frames
   and known cube displacements. Log polygon, confidence, jitter and rejection
   reason. Do not use the full red silhouette when side faces are visible.
4. **Start manually at the safe observation pose.** Chest automatic approach is
   deferred beyond the first milestone. Reproduce the demonstrated orientation,
   height and gripper opening manually. The first experiment changes only the
   cube XY location within the established capture region. Flat cubes and the
   same table height are required. Reject top-face angle changes beyond the
   demonstrated tolerance; center convergence alone is insufficient.
5. **Identify a local Jacobian.** At fixed commanded orientation and Z, issue
   bounded positive/negative base-X and base-Y probes, one at a time. Initial
   proposal: 1 mm probes, adjustable only after the image response and feedback
   show adequate signal. Save before/after joints, modeled TCP, target pose,
   timestamps, detected center and executor result. No motion failure fallback
   to commanded distance. Confirm return behavior and test an unused probe.
6. **Align only at safe height.** Execute one bounded XY correction, wait for
   completion/settling, acquire fresh image and feedback, then recompute.
   Start with <=0.5 mm per correction, <=5 mm cumulative path and <=10 steps;
   these are commissioning proposals, not validated operating limits. Configure
   a capture range and total offset suitable for measured coarse error later.
7. **Verify physical alignment independently.** Pixel convergence authorizes
   only `IMAGE_ALIGNED_PENDING_PHYSICAL_CHECK`. Check real contacts against cube
   center using direct front/side inspection and a ruler or physical reference
   as appropriate. Record evidence and measured/bounded error. No automatic
   closure or descent is permitted on the basis of pixel overlap alone.
8. **Add descent later.** Only after alignment, feedback, jaw clearance/travel
   and table/obstacle checks pass, validate the demonstrated descent in stages,
   then closure and lift. A taught path at one XY is not automatically safe
   when translated elsewhere; recheck its swept volume and approach clearance.

The immediate first executable deliverable is reference capture plus detection
preview, followed by supervised probes and finally alignment-only automation.
Teaching may involve manual grasp/descent before this deliverable; the first
AUTOMATED visual loop still has no descent/closure/lift commands.

## Control Contract

Define error as `e = current_top_center_px - reference_top_center_px` and fit
`delta_e = J * delta_xy`. Correction is `delta_xy = -gain * pinv(J) * e`.
The existing mapping convenience method uses this negative sign, whereas the
existing local servo helper multiplies its supplied error by a positive gain.
Do not connect them without an explicit error convention and sign-response test.

Robot FK remains useful for relative motion feedback and guarding, but is not
treated as independent physical metrology. Compare image response, fresh joint
feedback and executor status; disagreement stops the loop. Observation pose
reproduction is checked against the demonstrated image scale/geometry and
physical clearance as well as modeled Z/orientation. Tilt and depth changes
invalidate a local Jacobian; they are not corrected through a stale XY mapping.

Require finite fresh feedback, bounded joint changes, continuous IK seed,
workspace/observation envelope, actual gripper opening, and table/obstacle
clearance for every probe and correction. Stop on detection loss, poor Jacobian
rank/conditioning, stale state, motion timeout, unexpected image response,
orientation/Z drift, oscillation or exhausted path/iteration budget.
Reobserve before retry; do not silently continue from a rejected command.

Use only one right-arm control owner. Gravity compensation is for teaching;
automatic jogs require an explicit supported handoff into the existing execution
controller with current-pose hold. Do not run both CAN writers concurrently or
repeatedly switch controllers between visual corrections.

## Tests Before Hardware Alignment

- Synthetic known Jacobian: sign, axis coupling, rank deficiency and held-out
  probe prediction. Test both directions without mirroring assumptions.
- Recorded RGB: top-face vs silhouette, clipped face, merged cubes, occlusion,
  invalid depth and reference identity mismatch.
- Mock execution: stale/missing feedback, failed command despite FK motion,
  pose drift, cumulative limits, error growth and stop without descent commands.
- Real commissioning: handoff hold, probe/return, physical observation clearance,
  then repeated XY alignment from controlled offsets. Report pixel convergence
  separately from independently checked physical grasp alignment and grasp success.

## Stage Gates (User Requirements Updated)

Advance strictly in this order; software checks do not count as hardware passes.

| Stage | Acceptance evidence | Current result |
| --- | --- | --- |
| 1. Establish taught reference | Real centered stable grasp; intermediate safe descent records; cube restored to its success location; actual joints/gripper restored to observation; fixed camera and same physical orientation/height; saved RGB, depth and top polygon with actual feedback and confirmations | Recorder implemented; hardware success/reference not yet collected |
| 2. Validate top-face perception | Labelled recorded images at controlled XY offsets; compare true top centers and angle against manual labels; record detection/angle/depth failures, center error and jitter; freeze tolerances before acceptance | Not started |
| 3. Validate local Jacobian | Positive/negative X/Y measured feedback and image response; full-rank fit, residuals, unused-probe predictions and reverse consistency pass predeclared bounds; no failed-execution fallback | Not started |
| 4. Align at safe height | Fresh image -> detect -> error -> bounded XY move -> verified settle -> fresh image/state; known offset repeats; log convergence and all aborts; no Z/gripper command; manual physical-check terminal state | Not started |
| 5. Check physical error | Independent contact-center vs cube-center horizontal measurements at multiple XY positions; report each trial and repeatability; no RViz/FK/pixel-only success claims | Not started |
| 6. Add automatic grasp | Prior gates plus feedback, jaw travel, table clearance and translated swept-path checks; staged taught descent, slow closure, then lift with separate validation | Not started |

Initial software joint-restore tolerance (0.5 degrees) and gripper tolerance
(1 degree) are rejection guards, not independent physical metrology. A geometry
check at the observation pose remains necessary. Do not call a restored software
configuration a precisely restored physical pose.

Stage 1 tool: `scripts/record_wrist_grasp_reference.py` reads the existing live
state file and opens D435 only. It never sends motor commands or replays points.
Use a NEW session directory. Its top-face polygon is manually labelled; automatic
top-face detection and square/depth/angle rejection belong to stage 2.

Example sequence (run through the existing desktop terminal/environment):

```bash
python scripts/record_wrist_grasp_reference.py --session raw_data/grasp_reference/NEW_SESSION --note "physical safe observation checked" teach-point --kind observation
python scripts/record_wrist_grasp_reference.py --session raw_data/grasp_reference/NEW_SESSION --note "manually checked descent waypoint" teach-point --kind descent
python scripts/record_wrist_grasp_reference.py --session raw_data/grasp_reference/NEW_SESSION --note "centered stable grasp physically checked" teach-point --kind grasp_success --success-confirmed
```

Record each waypoint only when physically at that state; repeat the descent
command at each intermediate waypoint. The success record seals the teaching
sequence. Put the cube back at the original success location, restore the actual
safe observation configuration and gripper opening, then:

```bash
python scripts/record_wrist_grasp_reference.py --session raw_data/grasp_reference/NEW_SESSION --note "cube restored; same table, camera, height and orientation" capture-reference --block-restored --safe-pose-checked --descent-verified
```

In the capture window press C to freeze a fresh image with bracketing static
feedback; click the four top-face corners around the perimeter, then S to save.
R discards that frame and selection. Q exits without a reference. The center is
the square's projected diagonal intersection, not the silhouette centroid. The
camera stays open during review, but the saved image and feedback remain the
same captured frame. If the setup changes, discard it and capture again.

Saved points are absolute measured joint configurations, not commands. Future
jog input is relative base-frame XY displacement, applied exactly once to the
latest settled feedback pose to generate an absolute TCP target. Executor input
must be labelled absolute; cumulative counters never become a second position
increment. No command is allowed from an old observation or a failed action.

Required stop reasons for stages 3-4 include step/path/offset/iteration budget,
motion timeout, detection/angle/depth failure, stale or abnormal joint tracking,
invalid Jacobian, observation/workspace escape and collision risk. Numeric limits
must be configured and validated before the hardware pass. Pixel convergence
ends at `IMAGE_ALIGNED_PENDING_PHYSICAL_CHECK` and never triggers grasping.

No changes to Skill Graph, Task-aware Grasp Planner, Reorientation or ACT are
part of these stages. Physical kinematic accuracy remains unresolved.

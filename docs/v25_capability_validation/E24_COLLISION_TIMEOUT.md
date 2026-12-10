# E2.4 collision-service timeout and post-motion reconciliation

Baseline: `fcd21dca63c085a651979d17e30c09b9a2d10a45`. Failed experiment:
`v25_e2_basic_actions_004_20261210`, bundle
`general_a7b14d8a233a4ccb9121f8fac89599e7`. Six preceding primitive motions remain successful encoder-FK evidence; they were not repeated.

## Established facts

| Stage | Original measured wall time (s) | Result |
|---|---:|---|
| MoveIt execution | 3.822702 | success; target submitted and physical movement occurred |
| Post-MoveIt feedback | 0.010654 | received |
| Retained-reference handoff | 1.116993 | constant target; forward controller active, JTC inactive |
| prepare_pose6d | 8.471864 | collision-service timeout; six-dimensional correction not started |

The original `runtime_correction_corridor.json` records `checked=0`. Its first
`GetStateValidity` future did not produce a response within the existing 3 s
request timeout. This is an incomplete collision check, **not a collision verdict**.
The 8.47 s includes hold capture, reference generation and timing, discovery/state
acquisition and the request wait. It is not measured collision-computation time.
Original logs do not identify whether the server received the request or whether
the response was lost/delayed. DDS discovery, service scheduling and client receive
issues remain hypotheses; none is established as the root cause.

Original algorithm: service discovery <=4 s, complete JointState acquisition <=3 s,
then one serial request per unique exact physical configuration, <=3 s per reply.
There is no separate whole-path timeout in this function. Exact deduplication
already excludes repeated hold configurations. Seeded MIT setpoints are not
interpreted as physical robot configurations. No parallel checker or retry was added.

## Read-only measurements and deterministic reconstruction

Files are in private experiment archive `grasp/v25_e24_collision_diagnosis_20261210/`.

* Five current-state service calls before power-off: 6.396, 0.983, 0.832, 0.795,
  0.639 ms; all valid. This does not retroactively establish the failed request.
* Ten calls through the original complete checker: all passed; node lifecycle plus
  discovery/state/service wall time 1.012–1.227 s per call.
* Reconstructed original Cartesian reference from the original selected CAN anchor,
  original goal and unchanged model/timing configuration: original generation
  statistics reproduced (701 pre-retiming samples, 1099 IK iterations); 1067 timed
  samples, 15.32 s planned motion + <=6 s terminal settling. Reconstruction wall
  time 3.267 s, generation 2.629 s versus originally logged 2.421 s. These are
  different runs, not an optimization comparison.
* Exact physical-sample reconstruction: **766 unique configurations**. The original
  failure finished zero of these. The original reference CSV was not saved because
  preparation failed before its write; reconstruction is labelled non-executable.
* Saved-state, unchanged-scene service replay checked all 766 configurations:
  **all valid**, 0.478111 s wall time including final scene read; individual request
  mean 0.594 ms, min 0.450 ms, max 1.857 ms. Scene signature before/after and the
  original collision context all match:
  `8111d61524d7ad4903a0534fc71435c7c916aaf54f17b9b34a5e3470bf3e5d68`.
  This validates the reconstructed historical configurations in the matching scene;
  it grants no current execution permission and does not complete the old action.

## Minimal software changes

1. Existing collision JSON now records planned/unique sample counts, sample index,
   request send wall time, monotonic duration, response availability, discovery and
   total elapsed time, state header, and timed-out configuration. No timeout,
   collision rule, control algorithm or motion parameter changed.
2. Basic-action `failure_type` now falls back to the genuine executor evidence
   error. Previously this case retained detailed evidence but returned a null
   top-level failure type.
3. Extend the existing reconciliation script with explicit `--post-moveit` mode.
   It requires the genuine successful MoveIt receipt, actual feedback, successful
   constant-reference handoff and proof that correction did not start. It then
   uses existing passive feedback, original stable capture, retained command codes,
   controller ownership and protected-scene/current-state validity mechanisms.
   It acknowledges partial physical motion, never no-motion or action success.
   Historical result/job remain unchanged; an applied reconciliation archives the
   old active lock rather than deleting its evidence. Each later action still
   requires a newly prepared and collision-checked path.

The additional `reconciled_partial_motion` receipt label distinguishes this case
from the old `reconciled_no_target_motion`. It is not a new task scheduler or an
execution-success state. The no-target-motion entry remains ineligible for this
bundle. No manual per-action approval, collision exemptions or new control limits.

## Current hardware and unresolved items

A review-only reconciliation attempt stopped at `runtime_feedback_unavailable`.
A passive three-second CAN capture received zero frames. The operator then
confirmed that the robot had been powered off. **No reconciliation was applied,
no active lock was removed, and no movement, gripper or control-switch command
was sent during this investigation.**

After power-on, obtain current feedback and reconcile through a path appropriate
to the actual driver/power-reset state; do not assume the pre-power-off retained
reference still applies. The old interrupted action must not be replayed.
Remaining E2 combined/configuration/gripper tests and E3 have not been performed.
E3 also requires an actual red cube in the scene. These are hardware-validation
items, not reasons to repeat the preceding six successful motions.

## Tests

39 directed tests passed (collision evidence/timeout, distinct partial-motion
reconciliation, basic-action geometry/dispatch/holding and error propagation).
The broader run before the final added error-propagation test had 602 passes and
4 failures: tests instantiating a real runtime AttemptJobs directory encountered
its genuine active unknown lock (`attempt_busy`) rather than their expected
mock/disarmed result. This is not a clean full-suite pass. The live lock was
preserved; no production state was moved merely to make tests pass.

The transient service timeout root cause remains unproven. No automatic retry,
expanded timeout or claimed permanent fix is justified by these measurements.

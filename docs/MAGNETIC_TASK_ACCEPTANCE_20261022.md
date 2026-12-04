# Task-oriented magnetic-cube commissioning

Status: offline proposal and historical replay, not permission to move. This
supersedes treating submillimetre absolute accuracy or the0.35mm feedback gate
as universal prerequisites for project progress. Historical raw results remain
unchanged. Existing physical execution/probe locks are not removed by this file.

## What the task observation establishes

Operator physical tests show attachment at about3mm center offset or10deg
rotation offset for the50mm cube. This is a demonstrated example, not a
statistical capture envelope, simultaneous combined-offset guarantee, safe
collision clearance, permitted gripper error or proof of final alignment.
Approach speed, face normal, gap, polarity/load and existing-structure movement
can change capture behavior. Retain those conditions in subsequent records.

Separate three quantities:

1. Global localization: fixed marked supply/assembly locations and a manual
   coarse setup can replace high-accuracy global hand-eye positioning initially.
   No universal<1mm absolute requirement. Safe approach/descent and collision
   margins must still be independently checked;3mm is not an obstacle margin.
2. Local execution: signed actual relative motion, predictable gain, latency,
   repeatability, coupling and bounded post-stop behavior. ACT cannot rescue
   a command that barely moves or has unknown continuing execution.
3. Final assembly: measure center and angular residuals, connection after release,
   stability and displacement of prior assembly. Magnetic contact alone is not
   geometry success. Geometry acceptance limits remain unset until the intended
   structure's needs are specified; retain raw distributions meanwhile.

## Safety is separate from task precision

Keep fresh source/receive feedback, correct owned UUID/status, unambiguous
reference/command semantics, joint/workspace/swept-collision limits, physical
support/load continuity, supervision and a reviewed interruption procedure.
Client exit/JTC success/CANCELED do not independently prove physical stopping.
Do not clear integral, disable support, switch loaded controllers or send a
blind hold when status/feedback is uncertain. Any fault ends the block with no
retry/automatic next movement. ROS/CAN loss is not a proven automatic stop.

The previous0.366009mm model signal is close to this pose's encoder resolution:
one J1/J2 code corresponds to~0.2273mm, and neighboring-code reversals were
observed rather than sustained one-direction growth. It is NOT reasonable to
continue indefinite controller tuning only because it exceeds0.35mm by0.016mm.
Preserve the original failed precision test without upgrading it to a physical
safety failure or success. No further external micrometre-metrology campaign is
a mandatory project prerequisite on this evidence alone.

New OFFLINE task-stability budget: fixed-origin model excursion<=1mm over10s,
trend<=0.05mm/s, plus no loss of feedback or anomalous target/output behavior.
The1mm allowance is a provisional one-third of the observed3mm capture scale,
reserving budget for other errors, not a theorem that errors sum safely or a
claim of a universal magnetic tolerance. It is not applied to contact margins
or independent emergency limits. Reference/actual gap reset is not movement.
Raw extrema and trend are retained; no moving-origin or smoothing-based pass.

The task metrics never set safety_verified or execution_authorized true. Live
adoption requires review of the concrete environment, payload and exit plan.
Old strict diagnostics remain available, not silently edited into passes.

## Proposed finite response criteria

File: config/magnetic_cube_task_acceptance.yaml. Not consumed by an executor.

| Item | Discrete pilot criterion | Meaning |
|---|---|---|
| Direction | Correct signed projection; no reverse transient>0.3mm | Not just motion norm |
| Gain | 0.5..1.5 actual/command projection |2mm need not equal2.000mm |
| Repetition | At least two distinct runs per signed amplitude; gain range<=0.3 | Stable bias may be correctable; variable gain fails |
| Signal | Sustained detectable response>=0.3mm | Report baseline noise; do not claim physical precision |
| Latency | Detectable onset<=2s, >=50% response within5s | Screening ceiling, not ACT bandwidth certification |
| Coupling | Peak lateral<=max(0.5mm,50% command) | Record raw unintended axes |
| Plateau | Last1s XYZ span norm<=1mm | Separate raw transients from reported final median |
| Stop signal |10s fixed-origin excursion<=1mm, trend<=0.05mm/s | Performance evidence only, safety reviewed separately |

These are conservative pilot choices to approve, not empirically validated
plant limits. Record orientations/joints and clearance separately; translation
metrics do not certify them. No excessive overshoot may be hidden by a quiet
final window. Reject nonfinite/stale/discontinuous data. Historical onset time
is relative to the first trace sample, not exact measured motor latency.

## First proposed hardware round: at most8 commands

No new tests approved/executed by this plan. Do not start hardware implicitly.

1. Fresh preflight at a reviewed free-space pose clear of table/cube; actual
   full-robot state, payload, workspace/self-collision and available support
   verified for this session. No return to the high-load shoulder sweep.
2. Block A, separately confirmed: +2,-2,+2,-2mm along base X. Each command is
   relative to fresh settled actual TCP with fixed orientation, continuous IK
   seed and an absolute IK endpoint. Reference is only the zero-time entry,
   never an additive endpoint offset. Existing0.012rad joint-step gate stays;
   if it rejects a solution, send nothing rather than relax/reset/scale it.
3. Each goal's command, acceptance, reference, actual, MIT output, integral/
   gravity/effort, source timestamps, status and stop outcome are logged through
   a continuous10s post-stop period, including fault recording. Do not stop
   recording at an early precision excursion and call later data continuous.
4. End each trial independently. Stop the block on wrong direction, gain<0.25,
   no detectable response, unsafe coupling/overshoot, feedback/IK/limit/collision
   fault or uncertain stop. Do not try a larger displacement to hide failure.
   A weaker but nonsevere failure also prevents automatic advance.
5. Only after A passes and new confirmation: Block B +1,-1,+1,-1mm along X.
   Report the smallest VALIDATED level in this pose/load:1mm if both signs
   repeat, otherwise2mm if A passed. Do not claim the physical minimum or
   generalize to all poses. No0.5mm or expanded sweep in this round.
6. Y, then Z, then any required rotation need separate small confirmed blocks
   before corresponding attachment actions. Hold orientation in the first
   phase. No automatic descent/closure or integrated visual servo.

Candidate trials must be planned within a small inspected envelope (suggested
6mm TCP radius around the free-space test origin, subject to stricter actual
clearances), not inferred safe from magnet tolerances. Final collision/joint
and unplanned-motion criteria remain independently enforced. The constant-goal
cancel entry is NOT a displacement runner. The old probe remains blocked.
Any new live runner needs a separately reviewed interrupted/completed-goal
cleanup; never assume canceling an already completed goal removes its endpoint.
The minimal extra whole-arm run is conditional on that review and approval,
not a relaxation of motor feedback or support constraints.

## Finite controller decision

- Prefer existing JTC for this isolated comparison; entry time0 and absolute
  target semantics are the narrow corrected candidate, not proof of tracking.
- If target and MIT command are correct but J4 remains severely weak, halt
  Cartesian trials. One separately approved J4-only response comparison may
  isolate motor receipt/PD/load/friction/integral behavior. Historical records
  show~3.4% J4 command response, but not synchronized output during that trial;
  do not assign a sole root cause from later integral snapshots.
- Historical Stage3 forward-position sender is a reuse candidate, not a
  known-good millimetre interface: inspected records lack paired actual endpoint
  accuracy and its sender lacks an actual arrival gate. Current teleop also
  selects right_forward_position_controller; preserve it for possible reuse.
  Both ultimately share the hardware MIT/PD/gravity/integral path. Changing the
  transport alone may not fix a weak motor response, and a loaded controller
  switch can reset support. No live switch or old-script replay is authorized.
- No new integrator, catch-up offset, gains/torque-cap tuning or full control
  stack rewrite. One evidence-backed joint/interface decision replaces endless
  cancellation repeats. The previous global kinematic uncertainty remains open,
  but is not a mandate to restart hand-eye/zero/URDF calibration.

## Historical replay under the proposed task criteria

Reports: logs/20261022_magnetic_task_motion_review_01..03.json. Old files intact.
Recorded trial endpoint X=0.159mm; final-one-second trace median X=0.199mm.
These are different time/statistical definitions, both far below a2mm intent.
The latter gives signed gain~0.100 and fails onset/response/gain. Against the
biased sent Cartesian endpoint, gain~0.206 still fails. Legacy endpoint bias
is1.18284mm. Historical J4 response ratio is~0.0339. None is a test of the
repaired endpoint; repaired-command actual response remains unknown.

The canceled3.82786s segment has0.366009mm excursion and low modeled trend;
it is incomplete for10s, not rejected solely for the old0.35mm crossing.
The separate14.959s later segment has~0.32014mm excursion and passes the
proposed task signal check, NOT safety/physical metrology. The25.8709s gap is
reported, never filled or treated as continuous handoff evidence. No further
standalone cancellation marathon is proposed: integrate continuous logging in
the next approved finite comparison and stop immediately on genuine anomalies.

## Work priority

See MAGNETIC_ASSEMBLY_BASELINE_20261022.md for fixed-supply grasp/transfer/
pre-contact/attachment and ACT comparisons. Cameras/YOLO/point cloud/local
servo remain intact but are not gating the first fixed-supply baseline.

## Implementation and verification

Added an offline profile, `src/alignment/task_motion_metrics.py`,
`scripts/evaluate_magnetic_motion_offline.py` and focused tests. The metrics
separate raw transient checks, task response, fixed-origin hold signal and
same-command repeatability. No result authorizes execution or certifies safety.
Reports preserve source/model/config hashes and original raw recordings.

The transport-free `absolute_ik_plan` first reference point is now0s, consistent
with the installed JTC interpolation test and supported constant-entry evidence;
the absolute IK endpoint and original joint-step rejection remain unchanged.
This is not deployment of a motion runner or unsupported load-handoff proof.

Verification on2026-10-22:158 Python tests passed in2.77s; installed JTC native
interpolation CTest passed. Coverage includes severe under-response, predictable
partial response, inconsistent repeats, global-offset independence, raw
overshoot despite a good final median, discontinuous recordings, incomplete
hold and refusal to convert task metrics into movement authorization.

No ROS nodes/CAN motion calls, driver startup, controller switching, gripper
operation, gain/torque/integral changes, hand-eye/URDF/TCP/zero changes or new
physical tests occurred in this batch. Active robot/vision/ACT/graph settings
are not changed. Current physical power/driver state was not inferred from
the earlier2026-10-20 session. Future hardware tests require new confirmation.

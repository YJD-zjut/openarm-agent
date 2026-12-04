# Fixed-supply assembly baseline and local ACT evaluation

Plan only. No hardware commands, live configuration changes or automatic skill
graph execution. Motion/stop behavior needs the finite task-oriented review in
MAGNETIC_TASK_ACCEPTANCE_20261022.md before new tests are explicitly approved.

## Reuse actual grasp evidence, not an unverified replacement

The stock gripper's downward side pinch of50mm cubes is operator-proven.
Keep this orientation; do not develop new grasps or require Leader-Follower
teaching for the baseline. Preserve the actual records and successful lift:

- logs/standard_top_down_20261016/standard_top_down_grasp_template.json
- logs/standard_top_down_20261016/point_002_grasp_success.json
- Key actual grasp, lift and returned-open records referenced by that template.

The template explicitly states the cube was repositioned for later visual
reference WITHOUT a new closure/lift at that new position. It must not become
a second verified grasp trial. Repositioned_reference_02 is a useful image
reference, not proof its descent/grasp succeeds. Preserve both evidence chains.
Do not copy every old waypoint into a command queue after a power restart.
Check fresh start, table/tool/cable clearance, current payload and continuity;
plan only the required segments through existing IK/trajectory interfaces.

## Minimal scene

Use marked/fixed source and target locations, cube edges aligned to the chosen
grasp condition, same stock gripper and camera/bracket. Visually confirm real
verticality and contact center at a safe staging height. No renewed global
hand-eye/zero/TCP calibration campaign is required. Supply/target placement,
table clearance and finger travel still require physical checks, not FK alone.

Choose the FIRST attachment direction so the current grasp leaves the contact
region free. Do not insist on an arbitrary face that requires new yaw or
reorientation. Check the entire gripper/tool envelope, not just whether fingers
occupy a cube face. Grasp planning/Reorientation code remains available but is
not modified or needed for this first fixed arrangement.

Let n point from the existing cube center toward the desired source-cube center.
Nominal touching center separation is50mm along n; approach motion is toward
the existing cube (-n). A pre-contact source center can be written as
p_anchor+(0.05+g)*n. Choose positive g from actual clearance/load checks.
The reported3mm is center misalignment during attachment, NOT a measured safe
normal gap or gripper/table clearance. Never use it as those margins. Plan TCP
from the actual retained block-to-tool relationship, not cube center=TCP.

## Staged baseline, no one-click full grasp

1. After interface screening, approach the marked supply safely at the preserved
   orientation. Confirm pregrasp finger/cube center and table clearance.
2. Execute individually approved descent, low-speed closure and short lift.
   Reuse successful relative geometry, replan/verify from current actual state;
   no blind absolute-joint replay. Record command, actual and object retention.
3. Use an inspected clearance-height transfer path to the pre-contact region.
   Stop there, without beginning automatic contact in the same approval.
4. First attachment uses a simple geometrically specified approach plus magnet
   self-alignment, with independent supervision and an explicit interrupted/
   completed-action hold outcome. Record the existing structure before/after.
5. Release only after confirmed support/attachment. Verify the source remains
   attached after gripper opening and a specified observation period (initial
   pilot proposal3s). Do not count a cube held in place by fingers as success.
6. Start with three complete pilot cycles. A failure stops the current attempt
   for classification, not automatic retry. These trials establish a repeatable
   pilot, not a95% reliability claim. Separate pick, transport and attachment
   failures so easy magnetic capture cannot hide unreliable grasp/transfer.

If earlier geometry must be corrected at the marked site, store a new actual
trial/template version with evidence; do not overwrite the prior record or
silently edit the robot's global TCP. Final descent stays conditional on real
table and block checks even when coarse global position errors are acceptable.

## When ACT collection becomes useful

Discrete2mm/1mm success is NOT proof of high-rate action execution. A response
taking several seconds may support staged geometric approach but not a20Hz ACT
executor. After isolated response passes, review a short bounded sequence at
an achievable command rate using the SAME verified interface and logging; no
unmeasured rapid goal preemption. If it fails, do not bury lag in a new policy.

Only then collect Local ATTACH episodes from held source block at pre-contact
to alignment/approach/attachment. Do not include grasping and transfer as the
local policy's action segment. Primary observation: wrist D435 RGB, right-arm
actual state and structured goal. Preserve D415/YOLO/point-cloud/visual-servo
modules for later automatic acquisition; they are not the fixed-supply gate.

Action labels remain what the executor actually accepted/sent: right-command
delta TCP with an explicit frame and timestamp. Save actual executed motion
separately; do not substitute leader state or requested-but-rejected commands.
For the first fixed-orientation task, rotation fields can be masked/zero while
the6D schema is retained. Record image time, robot time, command acceptance time,
mode/phase, actual/command poses, gripper state and goal. Do not manufacture a
series of20Hz actions from one slow command. Recorder and control rates remain
distinct, with observation_t paired to the following command interval.

## Fair tests of policy value

Primary comparison:

- A: fixed geometric pre-contact/approach plus passive magnet alignment.
- B: same start/task geometry, ACT local correction plus passive magnet alignment.
- Recommended extra baseline when feasible: same local visual feedback with
  simple rule-based correction plus magnets. This separates learning value from
  the benefit of adding ANY feedback loop; no new servo is required now.

Use matched/recorded actual initial offsets and randomized method order. Keep
cubes, payload, grasp, approach envelope, target support/fixation, time/motion
budgets, sensing availability and release verification comparable. Record
human intervention as such, not policy success. Do not let one method quietly
use stronger fixture support or a different supply/grasp transform.

Start with the operator-demonstrated easy regime and measure magnet-only
success. Subsequently include boundary/outside-capture offsets and coupled
translation/rotation or clutter/previous-assembly constraints ONLY after
separate clearance checks/approval. Suggested research bins (not robot commands
or a guaranteed capture envelope):0..3,3..6,6..10mm translation and0..10,
10..15,15..20deg rotation. Do not assume simultaneous offsets are safe/reachable.
If first policy holds orientation, angular-offset tasks remain deferred rather
than claiming rotation recovery from translation-only control.

Report per regime: pick/transport success; attachment after release; final
center/rotation residual distributions; existing-assembly displacement;
detach/failure under subsequent operations; time, traveled distance, retries,
human interventions and stop faults. Fully symmetric cubes need symmetry-aware
orientation comparison (e.g. planar edge angle modulo90deg) and explicit
connection-face/graph geometry, not a fictitious uniquely identified face.

Final geometry criteria come from the desired structure, not the statement
that magnets can attach at3mm/10deg. Report geometric quality separately even
when binary attachment rates match. Small pilots should not claim significance;
later use sufficient repetitions, per-regime counts and uncertainty intervals.

## Return to composition

Once one local connection and its executor/data representation are repeatable,
compare a short chain and then an L/other multi-block structure using the
existing Skill Graph. Re-enable task-aware yaw/reorientation only when the
chosen connections require it and the corresponding control was validated.
Keep graph transitions at explicit grasp/held/pre-contact/attached/verified
states; a classifier or magnetic touch alone cannot advance verification.
Measure accumulated geometry error, structure displacement and recovery across
steps. This is where ACT must improve robustness/quality over passive magnets,
not merely demonstrate that two already aligned magnetic cubes stick.

No Skill Graph, Task-aware Grasp Planner, Reorientation, ACT or vision module
was edited in this planning batch. No ACT collection or automatic grasp started.

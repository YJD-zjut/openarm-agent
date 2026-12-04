# Minimal JTC repair and proposed hardware validation

Status: OFFLINE ONLY. No new motor commands, ROS control calls or deployment.
This document supersedes the earlier requirement to build an atomic hardware
support handoff/watchdog before any limited comparison. Those remain research
concepts, not scope for this iteration. No hardware code changes are proposed.

### Follow-up adapter implementation

`src/alignment/jtc_exit_transport.py` now implements the existing ROS message /
goal-handle binding against injected client, owned handle, spin and feedback
callbacks. It constructs no node/client/subscriber and is not registered in
the wrist probe or any executable. Authorization defaults false; tests supply
fake clients only. This supersedes the "binding not implemented" statements
below: the binding exists, but is not integrated, deployed or hardware-tested.

The adapter records owned UUID cancellation response and terminal result,
handles an empty cancel response by checking terminal state, rejects stale
source/receive timestamps, sends at most one completed-endpoint hold
replacement, and verifies actual/reference agreement plus 10-second residual
drift. Replacement acceptance is not success: its terminal result must succeed.
Final follow-up regression: 80 passed in 2.46 s, including adapter cancellation,
completed-goal replacement, empty-cancel completion race, unresponsive cancel,
stale feedback and accepted-but-terminally-failed replacement. No ROS node or
physical transport was created in these tests.
Additional exit-path review: 83 passed in 2.84 s; results and exact J4 support
accounting are in `logs/20261020_jtc_offline_rehearsal_01.md` with JUnit XML.
All terminal statuses now require terminal-result inspection before holding;
transport exceptions escalate and log failure still attempts operator alert.
Timeouts are bounded; no cancel-all, retries, motor-off or controller switching.
Preserving gravity/integral means leaving existing hardware state untouched,
NOT freezing it. That continued integral can still cause drift.

If a hold send times out, acceptance may be unknown; the adapter cannot claim
it stopped that command. It emits an operator-support fault and sends no
further target. If ROS, CAN or the client fails, independent passive support
remains mandatory. No code in this batch establishes physical safety.

## Existing controller capability audit

Installed package: ros-humble-joint-trajectory-controller
2.53.1-1jammy.20260611.085003; package.xml version 2.53.1. Installed headers and
upstream matching release inspected; upstream source is not a byte-for-byte
verification of the distribution's compiled binary.

Primary source:
https://github.com/ros-controls/ros2_controllers/blob/2.53.1/joint_trajectory_controller/src/joint_trajectory_controller.cpp

| Event | JTC behavior | Limitation on this OpenArm |
|---|---|---|
| Successful action | Repeats final point | Unmet target can keep moving actual arm |
| Cancel owned ACTIVE action | Terminal cancellation, measured-position hold | PD support changes; not a physical brake |
| Cancel completed action | Does not replace retained endpoint | Needs new reviewed hold action if fresh feedback/support available |
| Path/goal-time violation | Aborts and measured-position hold | Same support risk, not a validated safety stop |
| Client timeout | Not itself a controller event | Must explicitly request cancel and observe terminal status |
| Client SIGINT/exception | Depends on client's cleanup | Finally is not guaranteed, retained endpoint otherwise remains |
| SIGKILL/client crash | No client-death cancellation contract | Controller can finish/hold target; human/mechanical backup required |
| Feedback loss | No demonstrated physical fail-safe | Hardware integral freezes on stale feedback; other control output is not thereby disabled |

`cmd_timeout` exists but is evaluated after the last point and outside holding
mode. It is not a client heartbeat and cannot be assumed to rescue retained
success endpoints. No timeout setting was changed or queried on the live node.
JTC cancel, success and ordinary hold do not clear/freeze this hardware's
separate PositionIntegral. Gravity and integral remain enabled. Controller
deactivation is not a chosen stop route because this hardware resets integral
at interface transitions, potentially removing support.

## Minimal code, no architecture rewrite

`src/alignment/jtc_probe_plan.py` provides transport-free candidate plans:

- Absolute IK endpoint, old reference only at the first trajectory point.
  This removes the geometric support-offset bias without jumping reference
  at trajectory entry. It does NOT guarantee the ensuing PD support change
  is acceptable. Existing gravity/integral are retained, not increased.
- Reject initial gap >0.01 rad or absolute command step >0.012 rad. Preserve
  endpoint rather than scaling it and claiming the full TCP displacement.
  Recorded J4 old-reference-to-IK change ~0.01487 rad fails this bound; this
  historical state is NOT approved for direct replay. A no-gap synthetic entry
  confirms the IK endpoint matches desired model XYZ. Never reset a live
  reference to create that synthetic precondition.
- Explicit exit decisions and a bounded `resolve_exit` transport contract:
  query owned goal; cancel active goal; wait terminal status; handle completion
  races; use a fresh reviewed hold replacement only after success and only
  with support confirmed; observe actual hold. Reject/timeout/stale data
  escalates to operator without blind replacement or retries.
- Cancellation and hold are actual existing JTC operations, not a new hardware
  safety mechanism. The transport contract is tested using fake calls; NO ROS
  binding is registered and it does not provide a working remote stop today.
- A fixed-origin 10-second residual-drift monitor prevents slowly moving data
  from passing a sliding quiet window. Candidate bounds: 0.0008 rad per joint
  and 0.35 mm model TCP from first post-arrival sample; source gaps <=0.25 s.
  JointArrivalGate (0.001 rad, 2-second dwell) and existing TCP gates also apply.
  These candidate criteria are not physical accuracy certification.

The wrist probe remains unconditionally blocked. Older atomic-support state
machine is retained as offline historical code, not a deployment prerequisite
or claimed implementation. No gains, caps, firmware, model/calibration changed.

## Proposed limited real experiment: NOT authorized yet

Offline regression: 72 tests passed in 2.34 s. Includes recorded-data absolute
endpoint consistency and original-bound refusal, active cancel, completion race,
cancel timeout, stale feedback, rejected hold, residual drift and existing gates.
These are fake-transport/model tests, not hardware execution or plant validation.

Prerequisites: operator approval per stage; workspace away from table/cube;
passive mechanical support/fixture capable of carrying the arm without pinching
or constraining the intended small move; operator independent intervention
available. Do not rely on a person catching a moving arm, or power-off without
support. If adequate support cannot be arranged, do not execute these tests.
No auto retry or stage advance. Before stage A, a narrowly reviewed ROS binding
must implement the existing-goal cancel/hold contract and record goal UUID,
terminal status, ack timeouts and full actual/reference/compensation data.
This binding is not implemented/enabled in this batch; do not run old scripts
as a substitute. SIGKILL has no automatic safety guarantee with current JTC.

### A. Supported, zero-displacement hold/cancel

Purpose: validate existing JTC measured-position hold without a 2 mm command.
Command: after fresh actual/reference and zero-motion baseline review, submit
one 4-second constant seven-joint goal equal to the fresh existing reference,
zero endpoint velocity; while active request cancellation of its own UUID.
Do not clear integral, switch controllers or close gripper.
Observe: action terminal status, new reference, actual joints/FK, available
gravity/integral, support load change; remain supported during first handoff.
Success: terminal CANCELED within 2 s, reference agrees with cancellation-time
actual within 0.001 rad, no unplanned displacement/physical load release;
10-second drift monitor passes. This does not validate unsupported holding.
Stop: timeout, stale >0.25 s, nonfinite state, unexpected reference or support
change => abort stage, passive support carries load; no further hold retries,
controller switching or automatic motor disable.

### B. Successful-action endpoint and cleanup

Purpose: prove cleanup handles a completed goal (cancel alone is ineffective).
Command: same zero-displacement constant goal, let it succeed, then one reviewed
measured hold via existing action if fresh feedback and support are confirmed.
Success: replacement accepted, reference matches held actual within 0.001 rad,
no physical load loss, joint/FK drift bounds pass for 10 s. Record a graceful
client exit. Do not perform a real SIGKILL test until manual fallback is proven;
client-death fault remains simulated in this iteration.
Failure/stop/support procedure: same as A. Support remains independent of ROS.

### C. One absolute-IK local move

Purpose: isolate geometric endpoint correction from true joint response.
Command: compute base +2 mm X from fresh actual pose with fixed orientation;
solve from actual joints; points at 0.2 s old reference, 2.7 s absolute IK,
4.7 s same IK, zero endpoint velocity. If original 0.012-rad bound or any
collision/limit/freshness/support check fails, send NOTHING. Do not relax or
scale target to pass. Review modeled PD change kp*(IK-reference) beforehand.
JTC result is status only. Proposed per-goal joint tolerance 0.001 rad (stricter
than old 0.01, no persistent controller parameter edit); failed goal may itself
invoke measured hold, so A/B support validation is mandatory first.
Feedback: full actual/reference traces and raw timestamps; before/after FK;
J4 command, measured delta, residual error, integral and reported effort.
Success: all joints <=0.001 rad error for 2 s, existing TCP position <=1.5 mm,
Z <=1 mm, orientation <=0.5 deg and quietness gates; then 10-second drift check
and physical observation. Limits do not prove actual Cartesian accuracy.
Stop: total 15 s without acceptance, feedback loss, actual XY >6 mm, Z >2 mm,
rotation >1 deg, joint command/actual gap >0.02 rad, support anomaly or observer
request. Active goal uses verified cancel path; completed goal uses verified
hold replacement only with fresh data/support. No retries or larger motions.

### D. Conditional reverse comparison

Only after C passes and new approval: one similarly checked relative -2 mm X,
not absolute joint replay. Same acceptance, cleanup and support conditions.
No Y tests, Jacobian, images-as-success, descent or grasp in this batch.

## Finite decision if J4 still under-responds

If sent absolute IK matches desired FK and fresh JTC reference reaches it but
J4 remains far below command after 15 s, classify actual tracking failure at
the hardware MIT PD/gravity/integral/mechanical path, not top-face detection
or IK. Save time-aligned J4 reference/actual/available compensation and existing
codec audit; distinguish communication, friction/load bias, integral cap and
PD response only where evidence allows. No more upper-layer offsets/catch-up.
Limit next change to the evidenced joint/output path; propose it separately
before any gain, torque-cap or firmware change. If commands/feedback cannot be
observed reliably, report that evidence gap instead of assigning a root cause.

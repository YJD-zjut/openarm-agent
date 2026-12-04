# Single X Trial, 2026-10-22

## Scope

One +2 mm base-frame X target from current actual feedback, fixed orientation.
No repeated/reverse command, vision servo, descent, gripper command, gain,
integral limit, torque limit, zero, TCP, URDF or calibration changes.
The operator confirmed no contact obstacles. Model path checking covers
self-collision, not independent verification of the physical environment.

## Changes

- `scripts/run_single_task_motion_trial.py`: single-trial entry, plan-only by
  default; live freshness and ownership checks; actual-relative absolute IK;
  sampled state-validity checks; owned cancellation and post-cancel observation.
- `scripts/collision_check_only.launch.py`: execution disabled and controller
  action bindings removed. The initial execution-disabled configuration still
  created action clients and was rejected by preflight, not whitelisted.
- `src/alignment/task_trial_contract.py`: bounded goal construction and envelope
  checks. No authorization is inferred from an offline plan.
- `tests/test_task_trial_contract.py`: endpoint, bounds, ROS goal and UUID checks.

## Actual Trial

Evidence: `logs/20261022_task_motion_x_plus2_01.jsonl`.

JTC accepted one trajectory. Immediately afterwards, recording the goal UUID
raised `Object of type uint8 is not JSON serializable`. The response observation
did not run. The finally path canceled the owned goal: cancel reply matched the
owned UUID and terminal status was CANCELED (5). No second target was sent.

The trajectory was active briefly, so this was NOT a no-motion run. It is also
NOT a completed 2 mm response trial. Do not infer response gain or J4 tracking
ability from it.

Post-cancel recording contains 1,021 samples spanning 10.200 s. Model-FK maximum
excursion from the first sample was 0.385 mm, with fitted trend 0.000767 mm/s.
It passes the proposed task-level hold signal criteria, not hardware safety
certification or independent physical kinematic verification. JTC reference
was replaced by the measured hold on cancel; gravity/integral settings were
not changed by the test. The controller remains enabled.

## Fix And Remaining Work

Convert UUID bytes explicitly to Python integers before JSON serialization;
add regression tests for numpy uint8 and ROS goal construction. No automatic
retrial after this failure. The next authorized trial must recompute from fresh
actual/reference states and repeat all preflight checks. The intended 8 s
response and J4 tracking analysis remain unperformed.

The process can request owned cancellation on a handled exception/SIGTERM, but
cannot guarantee cancellation after SIGKILL, process/host death or transport
loss. A cancellation acknowledgment is not physical-stop certification.
No generalized or independently certified stopping guarantee is claimed.

## Authorized Retry: Completed Response Observation

After explicit operator approval, one new +2 mm X trial was executed using
fresh actual feedback. Evidence: `logs/20261022_task_motion_x_plus2_02.jsonl`.
No reverse, repeat, amplitude increase, controller switch or parameter write
followed this trial.

- Response observation: 7.999 s; maximum source-feedback gap 0.01494 s.
- Final one-second median model-FK displacement: X +0.816 mm, Y -0.044 mm,
  Z -0.005 mm. Gain relative to requested X displacement: 0.408.
- Sustained 0.3 mm onset: 2.339 s; sustained 1 mm response not reached.
- Peak cross-axis displacement: 0.256 mm; final-window span: 0.345 mm.
- Task-response screen FAILED gain, onset and response-time criteria. This
  is not a software execution error; the runner completed without exception.
- Final JTC reference equals the absolute IK solution on all seven joints.
  Reported hardware MIT position commands also equal that solution. These
  are host command-interface observations, not independent proof of motor
  firmware receipt or physical kinematic accuracy.

Joint changes below use pre-send actual feedback as origin and final one-second
median actual feedback as endpoint; values are degrees:

| Joint | IK command change | Actual change |
| --- | ---: | ---: |
| J1 | +0.0933 | 0.0000 |
| J2 | -0.0309 | 0.0000 |
| J3 | -0.0334 | 0.0000 |
| J4 | +0.3437 | +0.1530 |
| J5 | -0.0333 | 0.0000 |
| J6 | -0.1756 | -0.0219 |
| J7 | -0.4257 | -0.0656 |

The final commanded endpoint is no longer the old reference-offset endpoint.
Substantial actual tracking deficits remain at this hanging pose/load. J4 is
not the only deficient joint; no pose-independent minimum executable step or
repeatability has been established.

The owned cancellation was acknowledged with matching UUID and terminal
CANCELED (5). Post-cancel reference span was zero for all joints. Continuous
post-cancel observation lasted 10.210 s; fixed-origin FK excursion 0.349 mm,
trend 0.00156 mm/s. Proposed task-level hold signal criteria passed. This
finite observation does not establish indefinite stability or stop safety in
other poses, loads, communication faults or process failures.

Observed integral ranges during response (Nm): J1 [0, 0.1105], J4 [0, 0.3489],
J6 [0.1704, 0.2406], J7 [-0.1339, 0]. None reaches its configured cap in this
trial. J2/J3/J5 integral values remained zero. The reviewed implementation
integrates only above 0.0015 rad position error; those small commands/residuals
are below that threshold. This explains their integration eligibility, not
the physical reason for all tracking deficits. Do not infer integral
saturation, static friction, encoder calibration, or motor firmware behavior
as a proven root cause from these data alone.

Next scope is offline comparison of the reported MIT command/effort/feedback
and the existing SDK/motor execution path for J4/J6/J7 (also J1 if relevant),
including existing firmware readback and quantization evidence. Do not add
upper-level compensation, widen criteria, increase probe size or tune gains
to turn this failed screen into a pass. Any further physical comparison is
a separate reviewed experiment. Visual servo and automatic grasp stay off.

For metric replay, use the pre-send sample as origin and remove a duplicate
first response source timestamp only if it equals that pre-send timestamp;
do not merge gaps or interpolate missing motion feedback. All raw records
are preserved unchanged.

## Offline Motor-Path Follow-up

No new robot motion, motor parameter request, controller switch or control
parameter change was performed for this analysis.

New reproducible tools:

- `tests/native_mit_encode_replay.cpp`: stdin/stdout fixture linked only with
  SDK motor and encoder sources; no socket/CAN transport.
- `scripts/analyze_trial_motor_path.py`: replays recorded MIT outputs and
  rejects missing or discontinuous response evidence.
- `tests/test_trial_motor_path.py`: three passing regression tests, including
  native compilation and recorded-trial replay.

Machine-readable result: `logs/20261022_task_motion_motor_path_02.json`.
All 801 response observations were replayed through the actual SDK encoder.
Every final JTC reference and host MIT position output matches the IK endpoint.
Maximum position encoding error stays within one LSB (25/65535 rad).
Position code changes from the recorded pre-send MIT reference are:

| Joint | SDK target code change | Measured actual code change (tail median) |
| --- | ---: | ---: |
| J4 | +15 | +7 |
| J6 | -9 | -1 |
| J7 | -19 | -3 |

The command and actual columns have different explicitly defined origins:
pre-send MIT reference versus pre-send actual, respectively. They are useful
for showing the command survives encoding, not exact per-joint gain estimates.

The Oct20 historical readback reports CTRL_MODE=1 and matching position/torque
ranges; the corrected J3/J4 velocity range is VMAX=10. These are historical
readbacks, not fresh firmware interrogation. The current hardware process
maps `generated/j1_freeze_bridge_20261020/install/openarm_hardware/lib/`
`libopenarm_hardware.so`; telemetry confirms expected MIT gains in this run.
Source replay does not independently prove binary/firmware byte-for-byte
identity or motor receipt.

The SDK truncates unsigned quantization, so nominal zero velocity encodes a
small negative value (J4 -0.002442 rad/s, wrists -0.007326 rad/s). This is a
quantization characteristic, not evidence that it caused the observed large
position deficits. No encoder arithmetic was changed.

The bounded SocketCAN writer returns send success/failure and logs failures,
but `DMDeviceCollection::send_command_to_device` discards that boolean and the
hardware MIT telemetry is populated BEFORE the SDK send. No CAN_TX_HEALTH or
MIT-mode rejection was found in the current bringup log; current can0 counters
also show zero errors/drops. Absence of these faults does not prove receipt of
every frame in the completed motion trial. Do not change the send-error path
to motor-disable or controller-error without separate load-support analysis.

No reason was found to change target generation again or to switch from JTC
to a different upper-level controller: both the historical forward-position
interface and JTC use the same hardware MIT execution path. A switch alone
does not fix that path and can reset supporting integral state.

The next finite evidence step, if another motion trial is authorized, is
passive CAN capture synchronized with the same bounded test and ROS telemetry.
Do not inject diagnostic/parameter frames alongside the active driver. Compare
actual transmitted/echoed target codes, command cadence and motor feedback;
SocketCAN local echo still is not an application-level firmware acknowledgment.
If bytes/cadence are wrong, fix that specific sender defect. If correct and
tracking is still poor, proceed to a joint-specific motor/mechanical diagnostic,
not another mapping offset, larger probe, integral unloading or blind gain rise.

The physical cause remains unresolved. No repair of tracking, repeatability,
minimal effective step, visual-servo readiness or ACT bandwidth is claimed.

## Synchronized Passive Capture Trial

Operator approved continuation. One further +2 mm X trial used fresh actual
feedback, the same endpoint semantics and unchanged control parameters.
No reverse motion, increased command size or subsequent trial was issued.

Evidence:

- `logs/20261022_task_motion_x_plus2_03.jsonl`
- `logs/20261022_task_motion_x_plus2_03_can.log`
- `logs/20261022_task_motion_x_plus2_03_can_analysis.json`
- Decoder: `scripts/analyze_captured_task_trial.py`

The existing single-trial entry gained an optional passive `candump -L -x -d`
child process, checked for startup/liveness and closed after the trial. It
creates no CAN commands. A plan-only capture rehearsal passed before motion.

### Bus Evidence

During the 8 s response interval each arm joint has 800 TX echo frames and
800 RX feedback frames. Median per-joint command intervals are about 10 ms;
maximum intervals range 15.2-16.0 ms. In the plateau (3 s after command until
0.1 s before cancellation), 100% of captured position targets match the IK
endpoint's encoded position. Gains decode to the expected quantized values.
Feedback payload status is 1 throughout and payload motor IDs match CAN IDs.
No capture drop diagnostic was present. Echo plus feedback is stronger than
host-side telemetry alone, but not a firmware position-setpoint acknowledgment.

### Actual Response

Final one-second median model-FK displacement: X +1.432 mm, Y +0.308 mm,
Z -0.044 mm. Gain 0.716 alone is misleading: sustained positive onset is
6.190 s, sustained 1 mm response 6.212 s, and earlier X displacement reaches
-1.157 mm. The task screen fails onset, response time and reverse transient.

Time-aligned joint/compensation observations, relative to pre-send feedback:

| Approx. time | J4 change | J7 change | J4 integral Nm | Model X change |
| --- | ---: | ---: | ---: | ---: |
| 0 s | 0 degrees | 0 degrees | 0.350 | 0 mm |
| 2.5 s | +0.0219 degrees | -0.4153 degrees | 0.426 | -0.952 mm |
| 6 s | +0.0219 degrees | -0.4153 degrees | 0.650 | -0.952 mm |
| 8 s | +0.3934 degrees | -0.4371 degrees | 0.660 | +1.660 mm |

Planned J4 change was +0.3259 degrees; J7 -0.3955 degrees. The wrist responds
before the elbow, and the elbow's late motion changes the TCP displacement
direction. This is measured joint-response desynchronization at this pose/load,
not an IK endpoint or target-code loss. J4 integral grows before the late
motion and remains well below 1.5 Nm. Breakaway/stiction or load/model torque
mismatch is consistent with the pattern, but not uniquely identified. Do not
label saturation, firmware defect or mechanical binding as proven.

JTC owned cancellation was acknowledged and terminal CANCELED was recorded.
The subsequent continuous 10.210 s hold window has model-FK maximum excursion
0.383 mm and trend 0.000754 mm/s; task hold signal criteria pass. Cancellation
and this finite observation are not a general physical-stop guarantee.

The previous +0.816 mm and current +1.432 mm results are not interchangeable
repeatability trials: they start from different actual poses and retained
integral states. They do not establish a stable scalar correction factor.

### Finite Next Decision

Do not repeat more Cartesian 2 mm trials or resume visual servo/ACT execution
on this evidence. Sending frequency and plateau target content are adequate
in this captured interval; changing upper-level mapping or controller names
does not address the observed asynchronous joint response.

The next specifically reviewed experiment should isolate J4 response in a
bounded, unobstructed pose and record the other joints/retained support state,
rather than combine wrist and elbow changes again. Its small joint command,
duration, load-support and cancellation effects must be reviewed separately;
it is not authorized or executed by this report. If that reproduces delayed
breakaway, focus the finite repair on J4 motor/mechanical behavior and the
existing gravity/PD/integral interaction. Do not automatically reset integral,
increase gains/caps, inject breakaway torque or substitute a new controller.

Subsequent separately approved J4-only trial and its measured overshoot are
documented in `docs/J4_SINGLE_JOINT_REVIEW_20261022.md`. That result does not
retroactively pass the failed Cartesian response screen.

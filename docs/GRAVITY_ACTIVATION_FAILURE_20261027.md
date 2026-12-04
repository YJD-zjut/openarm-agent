# Gravity Candidate Activation Failure

## Observed State and Containment

After the operator reported power cycle and both arms hanging safely, the old
driver9043 was stopped. Fresh read-only queries found all16 motors disabled.
Candidate source, config, model and library hashes passed verification; the
candidate was loaded in PID12235. Right activation was requested once.
The existing startup checker rejected mixed enabled/disabled feedback;
no trajectory or gripper command was sent and no activation retry occurred.

Saved capture: `logs/stage3_recovery_hold_20261027_105753/can.jsonl`.
Audit: sibling `activation_audit.json`.
Only one J1 enable frame was captured, with J1 subsequently reporting state1.
J2-J7 remained state0. A later passive four-second observation confirmed that
split, so it was not just a state-transition sample. No raw capture of that
additional four-second interval was saved.

While still in the low pose with no trajectory performed, right hardware was
deactivated, candidate driver stopped and all16 motors subsequently verified
state0. Evidence: `logs/gravity_candidate_after_failed_hold_20261027_01.json`.
No running driver now supplies position support. No arm raise, observation
restore, Cartesian probe or grasp was performed with the gravity candidate.
This failed initialization cannot establish gravity support effectiveness.

## Source and Configuration Findings

The unchanged isolated SDK's enable_all loops through all motors. Its
send_command_to_device ignores the boolean result from write_canfd_frame;
the latter directly checks whether write returned a complete frame. Thus
host send failures can be lost to the activation caller. There is no per-motor
enabled-state acknowledgment gate inside that call. ROS hardware active is
therefore not sufficient proof of all motors enabled.

can0 and can1 currently have txqueuelen10 following USB reconnect and the
generic configure_canfd.sh initialization, which restores bitrates but not
queue length. The previously used delivery configuration requires32.
Historical `docs/CAN_DELIVERY_REPAIR_20261019.md` records actual ENOBUFS with
queue10 in a separately instrumented version. Today's capture has no send
errno telemetry or independent wire measurement. Missing captured enable
frames plus disabled feedback are consistent with lost commands, but do not
prove queue overflow or the exact failure point. Historical ENOBUFS must not
be presented as today's directly measured errno. Interface TX error/drop
counters also do not account for every rejected host socket write.

## Minimal Preparation Fix

No SDK retry, gain, integral, model or torque limit changes were made.

- Added `--queue-only` to `scripts/prepare_can_delivery_interfaces.sh`:
  driver-stopped guard, set only can0/can1 queue length32, no interface-down,
  bitrate change or motor packet.
- Added `scripts/gravity_candidate_unconfigured.launch.py`: reject a running
  driver or unreviewed queue/mode/bitrate, verify sealed source/library/model
  hashes and overlay, and load both hardware components unconfigured. It
  does not enable, spawn controllers or launch a trajectory.
- Added offline activation capture audit and four tests. Together with six
  candidate artifact checks,10 tests passed; shell syntax check passed.

The first next action is restoring the reviewed queue setting with admin
permission while no driver runs, then verify actual interface state. Do not
automatically retry activation after password entry. Any new low-pose hold
test is separate, retains seven-motor feedback acceptance, and must stop
progression on partial enable without compensating through extra torque or
blind repeated enable calls. If queue restoration does not resolve startup,
obtain actual host send return/errno evidence before changing SDK behavior.

## Queue32 Repeat After Explicit Approval

The operator entered the admin password. Readback confirmed both interfaces
UP, FD,1Mbps/5Mbps, queue32 and no driver. A read-only snapshot confirmed all16
motors disabled: `logs/gravity_queue32_verified_20261027_01.json`.
The operator then explicitly approved one repeat of low-pose holding only.

The sealed unconfigured launch entry passed its checks and loaded candidate
PID12830. No SDK, hardware source, gain, limit, model or other control setting
was changed between the two startup attempts. Initial physical joint angles
differed slightly, so this is not an exactly identical initial-state trial.

Evidence: `logs/stage3_recovery_hold_20261027_110454/result.json`, `can.jsonl`
and `activation_audit.json`. All seven enable frames were captured, one per
right joint, and subsequent right feedback was state1 for all seven. The
14-second holding feedback gate passed; settled per-joint range was at most
one encoder tick0.00038148rad (0.021857deg). Largest mean drift was J6 at
-0.00013123rad (approximately-0.00752deg), within the unchanged0.003rad gate.
Nonzero MIT feedforward fields confirm the gravity path is active; position
commands remained at the synchronized starting reference.

No trajectory, arm raise, gripper action or Cartesian probe was performed.
Right hardware remains active holding the low reference; left unconfigured,
grippers excluded. Feedback stability is not independent physical stability
or proof of high-pose support/tracking accuracy.

Queue restoration is associated with successful full activation and is a
supported practical configuration requirement. The capture still lacks direct
send errno evidence, so do not label queue overflow the uniquely proven root
cause. The scope ends here; no automatic observation approach or1cm test.

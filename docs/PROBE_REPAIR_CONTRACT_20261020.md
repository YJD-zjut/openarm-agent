# Probe repair: offline contract and deployment lock

Update: `JTC_MINIMAL_VALIDATION_PLAN_20261020.md` supersedes the hardware
handoff/watchdog development scope below. That protocol remains offline
research only; the current proposal reuses JTC and requires passive support
for its first cancellation/hold validations. Motion remains blocked.

## Status

No robot command was issued in this change. Existing controller processes were
not restarted or modified. This patch does not stop an already running robot.
The wrist-probe CLI rejects --execute before ROS initialization. Its move,
discrete_move, feedback_move, persistent_move and start_persistent entrypoints
also refuse before actuator access. There is no CLI/env bypass. Other general
robot tools are not a global emergency stop and were not changed.

## Priority 1: stop and load-preserving hold

The old JTC success path repeats the unmet endpoint. Canceling an active goal
does not establish a verified stationary, load-supported state. Clearing
integral or jumping reference to actual can remove supporting torque.

`src/alignment/probe_contract.py` specifies an OFFLINE supervisor:

1. Stop requested on completion, failure, timeout, feedback loss or shutdown.
2. Acknowledgement must confirm trajectory retirement, atomic load-support
   transfer, integral freeze (not clear), and an independent watchdog.
3. Missing capability => fault requiring operator, not "safe hold".
4. Fresh continuous stable feedback is required after acknowledgement.
5. Feedback loss or timeout => fault, never inferred success.

No transport implements these acknowledgements today. Therefore movement
remains blocked. Process crashes/SIGKILL require a controller/hardware-side
watchdog; a Python finally block cannot provide this guarantee.

Support-accounting simulation preserves old PD + integral at one instant:
new reference = actual, dedicated support = kp*(old reference - actual),
integral retained. Gravity, damping and velocity must be unchanged and the
handoff atomic. Out-of-allowance support is rejected, not clipped. This is NOT
a deployed torque controller: instantaneous continuity does not establish
equilibrium, preserve stability under model error, or prevent later drift.
No new torque allowances, ramp rates or live capability flags were introduced.

Before hardware implementation, specify existing torque-budget allocation,
measured velocity/staleness guards, hold-target generation, watchdog ownership,
inter-process cancellation ordering and an operator-assisted failure procedure.
Do not activate a naive sample-current or reset-integral implementation.

## Priority 2: explicit target semantics

`compare_targets` separates absolute IK intent from the retired reference-offset
candidate. The latter originally attempted to preserve supporting PD error;
it was not a geometric IK result. Recorded replay confirms ~1.18 mm bias.
Absolute IK is the geometric target for a future executor. Moving from the old
reference to it requires a separately verified support handoff; no live offset
removal has been deployed. The old implementation is retained behind the
unconditional suspension for audit, not used as the repaired executor.

## Priority 3: feedback acceptance and evidence

`JointArrivalGate` adds candidate independent joint accuracy (0.001 rad),
continuous 2-second dwell, max 0.0008-rad joint span, fresh increasing timestamps
with <=0.25-second gaps. These are offline candidate limits, not relaxed live
thresholds or a physical accuracy claim. Existing TCP pose/rotation/span gates
must also pass; JTC success alone cannot trigger capture/next motion.

Recorded J4 under-response must remain rejected even if a JTC result is success.
The offline analyzer replays the full recorded trace against the candidate gate.
The probe recorder now stores reference source timestamp and available dynamic
interfaces with their source timestamp and receive age. Missing compensation
stays explicit; reported effort is not labelled commanded total torque. These
fields have only code-level/offline validation, not new live acquisition.

Future executor must also record accepted goal ID/status/result and stop/hold
acknowledgements through completion; it is intentionally not enabled yet.

## Offline validation and remaining gates

- 41 tests initially passed: recorded target bias, 100 randomized torque
  accounting cases, partial handoff rejection, fault transitions, false arrival,
  oscillation/stale feedback and all suspended motion entrypoints.
- Final expanded regression: 55 passed in 2.23 s, including compensation
  timestamp capture, CLI rejection before session creation and existing
  response/servo gates. Recorded trace replay: zero accepted arrivals.
- These are unit/model simulations, not a realistic dynamic plant simulation.
  Friction/compliance/load uncertainty and actual J4 response remain unresolved.
- No change to gains, torque/integral limits, URDF, TCP, motor zero or hand-eye.

## Future staged hardware proposal (requires new operator approval)

First review and implement atomic support/watchdog ownership offline, with
failure injection for death of client, feedback loss and rejected goals.
Then, away from table/cube, supported and with independent stop available,
validate hold handoff alone before authorizing any displacement. Verify actual
joint/physical motion and no residual drift after stop. Only then compare small
absolute-IK commands with complete actual/reference/compensation traces, one
stage at a time; keep existing gains/caps and no automatic retries. Reject J4
under-response independently. Resume Jacobian only after repeated motion and
stop/hold acceptance. No such hardware stage is approved or run by this patch.

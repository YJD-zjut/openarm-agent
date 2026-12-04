# J6Kp20 First Cold Load and Low Hold

The user reported a power cycle and approved restarting the new candidate.
Passive right feedback confirmed all seven motors disabled before old launch
PID27844/driver27848 was stopped. Subsequent stopped-driver state queries
returned8/8 disabled motors on each bus; no raw query ran alongside a driver.
CAN-FD1M/5M queue32 was retained without resetting either interface.

Current right posture differed from the old generic start template in J3.
It was not accepted by loosening the template: the existing reviewed-start
route was used. Current low TCP model height0.0967m and near-hanging shoulder/
elbow checks passed.257 actual-centered model states (centre plus0.015/0.030rad
seven-joint envelope corners) and both gripper openings gave514 valid checks.
Predicted gravity remained below unchanged caps. This finite sample review is
not proof of all physical environment/uncertainty combinations.

The launcher allowlist was extended only with the sealed J6Kp20 profile;
existing source/library/config/model/CAN guards and unconfigured start remain.
The first startup-validator invocation occurred before the new library had
loaded and exited at its pre-activation provenance check with no commands.
After driver readiness was confirmed, the validator was run once successfully.
No failed motor activation was retried.

New driver33316 maps only the candidate hardware library:
`ef5b750e0ef526982d0f64d8a495ff91fd1dba8d69d04510b12ca7a664458005`.
The controller window was opened. Initial actual state was synchronized to
command before activation, not restored to any saved elevated goal.

Evidence:

- `logs/j6kp20_cold_prestart_20261027_1741.json`
- `logs/j6kp20_low_start_review_20261027_1743.json`
- `logs/stage3_recovery_hold_20261027_174332/`: result, raw CAN, activation
  audit and captured gain audit.

All seven enable frames were captured, with final state1 feedback on all seven
right motors.14second holding feedback gate passed. Settled per-joint spans
were at most one position tick0.02186deg and mean drift below the unchanged
gate. Captured J6Kp19.9023/Kd0.69963 match the candidate; all other gains match
the baseline. No gripper command, motion trajectory, approach or probe was sent.

Current state: right hardware active holding the new low-position reference,
left hardware unconfigured, no robot controllers spawned. Model-only MoveIt
was stopped after review. Physical stability is not independently confirmed;
low holding feedback does not demonstrate elevated support or gain improvement.
Fresh approach planning and comparison endpoints remain separate stages.
Runtime status is in candidate `DEPLOYMENT_STATUS.json`; build/seal flags in
earlier artifacts describe the historical build stage and are retained.

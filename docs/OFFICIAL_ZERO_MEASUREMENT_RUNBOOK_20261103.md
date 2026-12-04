# Supervised right-v1 measurement runner

Software entry: `scripts/run_official_zero_measurement.sh`. The old official
top-level remains disabled; this entry initializes the reviewed SDK itself and
invokes only the repaired right-arm measurement sequence. No persistent-zero
API is exposed. This is runnable measurement software, not hardware-validated
whole-arm zero calibration. Do not equate its contact detections with certified
mechanical references or write zeros using the old script afterward.

Preview, no SDK load or motor commands:

```bash
bash scripts/run_official_zero_measurement.sh
```

First supervised hardware session, in an interactive terminal only:

```bash
bash scripts/run_official_zero_measurement.sh --execute --supported --clear-workspace --brake-ready
```

The flags acknowledge physical conditions; they do not bypass timestamp,
motor-state, temperature, initial-stationarity, near-hanging-start, exclusive
writer, search-travel or torque checks. Remove camera/mount/block, close the
empty stock gripper, support the arm, clear the complete robot/cable sweep and
keep the physical brake accessible. There is no automated whole-sweep collision
clearance guarantee. Check every proposed stage on site; do not proceed if the
arm, left arm, wiring, or support arrangement obstructs it.

Execution enables measured-pose support after initial disabled-state and
one-second stationarity checks. It uses the existing guarded-homing holding
gain profile, scaled/bounded model gravity, and DM4340_48V for J3/J4. These
calibration holding settings differ from the Stage 3 task controller and are
recorded in outgoing command logs; no task-controller gain file is modified.
Every interpolation/search requires `s`. There is no unattended full sweep.
Search advances at 0.02 degrees per nominal 5 ms tick, has a bounded lead,
120-second maximum, signed persistent contact checks, fresh all-eight-motor
feedback and per-axis travel/effort guards. Timing may be slower under load;
interpolations are limited to a proposed 5 deg/s and checked for deadline
overrun. Non-selected motor movement above 2 degrees stops progression.

Space/q/Escape/Ctrl+C pauses progression; the last complete position, gains and
feedforward vector is retained. This is not an immediate motion stop: use the
physical brake for abnormal movement. Communication failure is logged and
cannot be reported as a successful hold. A persistent hold loop stays alive
after success/failure. Only `d`, with the arm supported, disables and exits.
No automatic re-enable, restart, zero write or shutdown-disable is performed.

Logs: `logs/official_measurement_YYYYMMDD_HHMMSS.jsonl`, including measured
initial states, SDK path, checkpoints, feedback at up to 20 Hz, complete
retained commands, result/fault and explicit operator disable.

Validation completed without motion:

- 28 focused tests, including complete mocked sequence, fault hold, stale data,
  noninteractive execution rejection, no zero-write API and CLI preview.
- Installed SDK MITParam attributes and DM4340_48V availability checked.
- Kernel-timestamp CAN feedback exercised on the real bus using state-query
  frames only: 8/8 replies disabled, maximum observed age about 9.7 ms.
- No motor enable, limit motion or persistent-zero write was run to validate
  this new entry. The first physical run remains a supervised commissioning
  experiment; no physical accuracy, support stability or contact threshold is
  certified by the offline tests.

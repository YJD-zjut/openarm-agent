# Guarded Joint Zero Calibration

The original `openarm_can/setup/zero_position_calibration.py` filename now
forwards to the new tool. The old implementation is archived as
`zero_position_calibration_legacy_reference.py` with direct execution disabled.
It cached copies of motor states, aliased J1 and the gripper, lacked bounded
contact searches, and did not execute its computed zero target before writing.

## Scope

The initial profile supports the stock OpenArm v10 right wrist on `can0`:
J5, J6, J7. Default selection is J5. J1-J4 are unavailable until their
mechanical references and collision-free preparation are validated.
The legacy J2 reference conflicts with the model. Gripper calibration is
separate; this tool never zeros the gripper.

Software tests and offline model checks are complete. Hardware contact
thresholds, holding gains and the wrist sweep require a supervised first run.
Torque contact can also indicate an obstruction; it does not prove a mechanical
stop. Clear the wrist sweep and remove the calibration board/source block.

## Commands

Preview without enabling motors or importing the CAN SDK:

```bash
bash scripts/run_guarded_zero_calibration.sh --dry-run --joints J5 J6 J7
```

Real measurement and return to computed zero, without persistent zero writes:

```bash
bash scripts/run_guarded_zero_calibration.sh --execute --joints J5
```

Allow the verified selected motor's persistent zero write:

```bash
bash scripts/run_guarded_zero_calibration.sh --execute --joints J5 --write-zero
```

These arguments also work through the original Python entry point after
sourcing the OpenArm workspace.

To open the interactive control window directly:

```bash
bash scripts/open_joint_zero_calibration.sh --execute --joints J5
```

## Operation

1. Prepare an empty gripper, stock gravity model, no wrist camera/mount, and a
   supported arm with clear space for the selected wrist's full rotation.
2. Stop other CAN writers with the arm supported. Startup refuses another
   gravity, hardware-controller or teleoperation process, then holds the
   fresh measured pose.
3. Press `s` to measure the next selected joint. The tool backs away, slowly
   finds one stop twice, finds the opposite stop twice, checks repeatability
   and total travel, returns to computed zero and verifies settling.
4. `ZERO READY` means measurement passed. The arm remains held. Another `s`
   measures the next selected joint, if any.
5. With `--write-zero`, `w` writes only the currently verified motor. Keep the
   arm supported: that motor is briefly disabled; other motors remain held.
   Drift, stale state or a failed zero-pose check prevents writing. Zero
   feedback is checked before re-enabling with a coherent target.
6. Space, `q`, Escape and Ctrl+C abort motion and hold. They do not disable
   the arm. With the arm supported, `d` disables and exits.

Feedback failure cancels pending write permission. If confirmation fails after
a zero command, the log records that state and the selected motor remains
disabled. Support it, inspect the log, and restore measured-position control.
Persistent writes are never blindly retried.

## Configuration and Results

`config/joint_zero_calibration.yaml` holds speed, contact confirmation, torque
thresholds, temperature, feedback timeout, allowed travel, backoff, repeat/span
tolerances and holding gains. Contact requires movement, low velocity, signed
residual torque and persistence. A single torque spike is insufficient.

The zero calculation is
`q_zero = ((q_lower - reference_lower) + (q_upper - reference_upper)) / 2`.
For a symmetric wrist this is the measured midpoint. Measurement alone moves
to `q_zero` and leaves the encoder origin untouched.

Each run produces a timestamped JSON log with profiles, event traces, measured
stops, computed zero, verified arrival and selected-motor write status.
After a persistent write, old joint trajectories and robot-dependent camera
calibrations require validation/recalibration. Do not combine the old software
offset candidate with a newly corrected motor zero.

## J4 Lower Reference

J4 is not a wrist midpoint calibration. General J4 selection stays disabled.
After clear-workspace preparation near the straight reference (J4 within
10 degrees), `--joints J4 --lower-reference-only` performs two negative
reference contacts and backs off without permitting any zero write.

Only after accepting the lower-stop-to-model-zero assumption, use
`--joints J4 --lower-reference-zero --write-zero`. This repeats measurement,
checks a third contact and stationary feedback, then makes the selected zero
available to `w`. It does not write automatically. The operator must support
the arm for controller handoffs and the selected-motor disable/write interval.
Contact confirmation freezes the command instead of continuing into the stop.

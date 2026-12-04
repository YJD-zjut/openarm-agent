# J6 Motor Parameter Audit

This work was offline only. No CAN queries, motion, driver stop, mode change,
gain change, zeroing or parameter writes were performed. The J6 Kp 14.52
candidate remains active and retains its existing target.

## Historical Evidence

`logs/20261020_right_motor_encoding_parameters_02.json` contains raw J6 replies:

| Field | Historical Value | Scope |
| --- | ---: | --- |
| CTRL_MODE | 1 | SDK enum MIT; not a fresh read |
| PMAX | 12.5 | Position encoding range |
| VMAX | 30 | Velocity encoding range |
| TMAX | 10 | Effort encoding range; not proof of available physical torque |

These J6 fields match the currently tested SDK's DM4310 table. The same old
file's aggregate `all_match=false` comes from the already known J3/J4 VMAX
8 versus 10 mismatch, not a J6 mismatch. This audit does not revisit that
separate issue or establish physical motor identity from a source type table.
Current firmware/mode, overcurrent-related registers, and operating current
limits have not been freshly read. No limit-root-cause conclusion is justified.

## Existing Torque/Feedback Logs

J6 command/state frames were paired with the preceding command within 25 ms.
The SDK-range estimate was Kp*(q_ref-q_actual)+Kd*(v_ref-v_actual)+feedforward.
Output: `logs/j6_motor_parameter_offline_20261026.json`.

| Capture | Paired Frames | Mean Absolute Difference, SDK Effort Units | Correlation |
| --- | ---: | ---: | ---: |
| J6 direction pair, Kp 13.2 | 8391 | 0.01073 | 0.99914 |
| Positive segment, Kp 14.52 | 5755 | 0.01100 | 0.99892 |

Feedback state codes are 1 throughout these captures. No enable, disable or
zero packet appears in the selected J6 intervals. Reported effort responds
to the PD command, but the effort field is not independent output-shaft
torque metrology. Agreement neither establishes internal current headroom
nor excludes friction, load, transmission issues, or firmware limiting.

## Why Live Raw Queries Are Not Used

The SDK's read frame is CAN ID 0x7ff, payload
`[motor_id_low, motor_id_high, 0x33, RID, 0, 0, 0, 0]`.
Its response shares the motor's state receive ID. In the current SDK,
`DMCANDevice::callback` in STATE mode passes any eight-byte frame on that ID
to `parse_motor_state_data`, which does not distinguish parameter replies.
For example, a motor6 parameter reply starts `[6,0,0x33,...]`; treating its
bytes 1-2 as position yields a fictitious angle near -12.48 rad.
No such concurrent query was sent. Do not run a second raw query owner beside
the live driver, switch its callback parser ad hoc, or disable its guard.

The local manufacturer communication example is also unsuitable as a read-only
tool: it enables all motors and later sends zero-gain MIT commands. It was
read as source only, not executed.

## Minimal Reader Extension

`scripts/read_motor_encoding_parameters.py --j6-diagnostics` reads only motor 6.
Default behavior still reads the original encoding profile. The opt-in field
list adds SDK names KT_Value, OC_Value, MAX_SPD, TIMEOUT, hardware/software
versions, I_BW, KP/KI_ASR, KP/KI_APR, IQ_c1 and sub_ver.
These additional values have no assumed validated operating defaults or units.
OC_Value must not be equated to available running current, nor TMAX to an
independently established torque cap. Firmware-specific interpretation remains
unresolved until authoritative information/readback is available.

Only the 0x33 opcode can be constructed. No enable, zero, mode write, flash
save, gain write or torque command is available. Driver-stopped checks remain
before socket creation and every request; there is no override option.
Integer fields follow the SDK's RID ranges. Unrelated replies and nonfinite
values are rejected. Raw response hex and unknown diagnostic values are saved;
unknown values are not declared valid settings merely because they replied.

27 focused offline tests passed, including motor6-only selection, read-opcode
invariance, register allowlisting, integer/float decoding, active-driver refusal
before opening a socket, and simulated replies without physical CAN access.
Test command uses PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 to avoid a local incompatible
third-party pytest plugin. No hardware read was performed by these tests.

## Remaining Physical Step

A fresh parameter read requires an agreed low-pose/stopped-driver window with
appropriate support. Do not stop the current raised arm just to query it.
After stopping the driver safely, the raw reader can query powered motors
without enabling or moving them, then preserve the result before normal
current-position initialization is restored. This physical step is not yet done.

Prepared command, not executed:

```bash
/usr/bin/python3 scripts/read_motor_encoding_parameters.py \
  --interface can0 --j6-diagnostics \
  --output logs/j6_diagnostic_parameters_fresh.json
```

## Fresh Read After Operator Support Confirmation

The operator subsequently confirmed support. The right forward controller was
deactivated, hardware transitioned to inactive (its existing deactivation
disables the arm), and driver PID 14309 was stopped. The raw reader then
queried only motor6. All 17 allowlisted fields replied on the first attempt;
no enable, zero, mode/gain write or save command was sent by the reader.

Evidence: `logs/j6_diagnostic_parameters_fresh_20261026_01.json`.

| Register | Fresh SDK-Decoded Value |
| --- | ---: |
| CTRL_MODE | 1 (MIT) |
| PMAX / VMAX / TMAX | 12.5 / 30 / 10 |
| OC_Value | 0.800000012 |
| KT_Value | 0 |
| MAX_SPD | 600 |
| TIMEOUT | 0 |
| I_BW | 1000 |
| KP_ASR / KI_ASR | 0.00372 / 0.002 |
| KP_APR / KI_APR | 54 / 0 |
| IQ_c1 | 2500 |
| hw_ver / sw_ver / sub_ver | 0 / 925970485 / 52 |

Software-version reply bytes are `35 30 31 37`; their ASCII rendering is
`5017`, but this audit does not infer a firmware release date/version scheme.
The raw bytes and integer decode are preserved. `all_match=true` validates
the four expected mode/encoding fields and reply completeness, not the
correctness or suitability of all diagnostic register values.

The retrieved manufacturer DM-J4310-2EC V1.1 manual distinguishes MIT control
from its position-speed cascaded control mode and documents the packed MIT
Kp/Kd/position/velocity/feedforward fields. Therefore KP_APR=54 must not be
silently substituted for transmitted MIT Kp, and KI_APR=0 alone is not proof
that changing it would fix this MIT trial. No internal loop parameter was changed.

Primary manual hosted by OpenArm:
https://docs.openarm.dev/assets/files/dm4310-5d089e0b013d8e2fc203c5b670008a66.pdf
(printed pages 5-7, working modes and frame layouts).

The available model-specific manual does not establish the units and exact
firmware semantics of this instance's OC_Value, IQ_c1 or KT_Value registers.
Do not interpret OC_Value=0.8 as a 0.8A operating current cap, IQ_c1=2500 as
a 2500mA cap, or KT_Value=0 as a proven failed torque constant. Internal
current limiting remains unresolved; mode/encoding mismatch is not observed
for J6. This read does not establish a repair or a mechanical root cause.

Current state after the read: the robot-control driver remains stopped and
does not provide position support. No automatic re-enable, return trajectory
or parameter change was performed. The operator was told to retain support
or place the arm stably in its natural hanging pose before releasing it.

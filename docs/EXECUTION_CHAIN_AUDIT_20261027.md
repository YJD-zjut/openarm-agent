# Offline Execution Chain Audit

## Evidence and Scope

No robot commands, runtime parameter changes, driver restart or live register
queries. Source: the unchanged sealed J4Kp58.08 workspace and
`logs/actual_relative_x20mm_20261027_1647/` saved plan/raw CAN/MIT analysis.
Numeric audit saved as `execution_chain_audit.json` in that directory.

## Source Trace

- Hardware `v10_simple_hardware.cpp`, `write`: each arm joint passes its
  position command, velocity command, fixed Kp/Kd and requested effort plus
  applied gravity term directly to `mit_control_all`. No additional arm joint
  position offset or integral is present in this tested write path.
- SDK `dm_motor_device_collection.cpp`: `mit_control_all` iterates motors in
  order. MIT mode is required; SDK constructs and writes an MIT packet.
- SDK `dm_motor_control.cpp`: position, velocity, gains and feedforward are
  range-clamped and quantized into their protocol fields. No extra PD position
  correction or gravity calculation occurs in this encoder.
- `gravity_feedforward.hpp`: KDL gravity uses actual feedback, scale0.75,
  startup ramp2seconds, per-write slew0.04 and per-joint feedforward caps.
  These caps apply to gravity FF, not total motor-internal P+D+FF torque.

## Saved Wire Checks

All seven endpoint position codes match floor-quantization of their planned
absolute IK targets exactly:

| Joint | Expected/observed position code |
| --- | --- |
| J1 | 34961 |
| J2 | 35183 |
| J3 | 29703 |
| J4 | 37407 |
| J5 | 35331 |
| J6 | 34753 |
| J7 | 29136 |

Recorded FF codes did not reach0 or4095. The FF values also remained below
the existing gravity caps. Largest observed command-frame gaps per joint
were17.29..25.89ms. This does not prove absence of transport loss: the SDK
does not propagate write failures and capture gaps are not bus delivery
acknowledgements. No long missing-command interval is demonstrated here.

The earlier MIT analysis retains the state-code, fixed-gain and velocity-code
checks. Motor-internal limits cannot be inferred from protocol FF headroom.

## Endpoint Accounting

| Joint | Error deg | P SDK | D SDK | FF SDK | P+D+FF SDK | Reported effort SDK |
| --- | --- | --- | --- | --- | --- | --- |
| J1 | 2.501 | 2.878 | -0.0005 | 4.312 | 7.189 | 7.134 |
| J2 | -0.350 | -0.402 | -0.0016 | 1.490 | 1.086 | 1.041 |
| J3 | -0.525 | -0.553 | 0.0000 | 2.564 | 2.011 | 1.991 |
| J4 | -0.525 | -0.531 | 0.0001 | 1.361 | 0.830 | 0.802 |
| J5 | 0.721 | 0.166 | -0.0004 | -0.042 | 0.124 | 0.113 |
| J6 | 1.749 | 0.440 | 0.0003 | -0.012 | 0.428 | 0.418 |
| J7 | -0.219 | -0.050 | -0.0001 | 0.002 | -0.048 | -0.057 |

These are calculations using SDK assumptions, not calibrated shaft torque.
The effort feedback is not an independent torque sensor. Agreement with a PD
estimate does not prove mechanical force delivery, motor-internal limits,
friction, absolute encoder correctness or physical kinematic accuracy.

J1 FF4.312 is below its FF cap6; total estimated effect7.189 is not clamped
to6 by the shown software path. Do not call the6 cap an observed total torque
saturation. J6 retained positive position error and approximately0.44 SDK
units of proportional effect despite ongoing unchanged commands. This is
evidence of residual closed-loop error, not proof that commands were lost.

## Diagnosis Boundary and Next Decision

The target now reaches saved CAN position fields as intended. Further changes
to upper-level IK offset/scaling cannot be justified as a fix for this test's
execution error. The remaining question is the physical response/equilibrium
of the loaded MIT position loop, with J1/J6 prominent but not exclusive.

The available records do not uniquely separate gravity-model mismatch,
friction/hysteresis, motor-side configuration/current limits or other actuator
behavior. No basis exists to declare any one of these a proven root cause or
to automatically raise gain, torque limits or gravity scale.

Do not repeat the full horizontal probe again unchanged. A subsequent finite
diagnostic, if approved, should isolate one suspect joint in a reviewed clear
pose, state an absolute target relative to actual feedback, and compare its
wire command, actual endpoint and support/holding response independently.
Its amplitude must come from reviewed joint/path evidence, not an unbounded
increase to overcome resistance. Current elevated holding must not be
interrupted for raw motor register reads; any disabled-state configuration
inspection requires a separate supported low-pose handover. Coarse historical
task capability is not disproved by these local tracking limitations.

# J4 command and residual-control boundary

Offline follow-up only. No motor commands, cancellation, controller changes,
integral clearing, gains, torque limits or geometric parameters were changed.

## Existing record and command path

The historical J4 pre-motion actual was 1.896505684 rad, old reference
1.900119712 rad, sent endpoint 1.888862784 rad and absolute IK 1.885248756 rad.
The legacy reference offset therefore affected the endpoint; it is distinct
from weak actual response. After the trial actual was 1.896124208 rad.

The current hardware position path uses pos_commands directly unless measured
gravity mode is active; it adds gravity, integral and any effort command to the
feedforward field, not to position. Do not generalize current source to a
byte-for-byte audit of every historical binary.

Recompiled SDK encoding regression test passes with no socket: the historical
J4 position command changes by -30 raw codes; absolute IK by -39 codes.
Position LSB is 0.000381476 rad (0.0218569 deg). The command is not rounded away
by SDK position encoding. This is not proof of CAN receipt or motor response.

At historical trace times 4.71 and 15.01 seconds reference-minus-actual was
-0.00764290 and -0.00726142 rad. At nominal kp=60 these correspond to position
PD components -0.45857 and -0.43569 Nm, excluding damping and feedforward.
The trace does not contain synchronous output/integral/effort values, so no
historical net-torque claim is justified. The +1.5 Nm integral seen about eight
minutes later must not be substituted for the integral during this motion.

## Exact helper characterization

Native test `tests/test_j4_integral_boundaries.cpp` includes the unchanged
PositionIntegral header and passes under -Wall -Wextra -Werror. No ROS/CAN.

- At current J4 error -0.00114443 rad, an initially zero integral stays zero
  for 15 seconds; an initially +1.5 Nm integral stays +1.5 Nm. This follows
  from the 0.0015 rad integration deadband and retained-support design.
- The independent arrival limit is 0.001 rad. Thus an observed static error
  can fail arrival without triggering additional integral correction. This
  does not prove that changing the deadband would fix friction or load.
- With hypothetical initial +1.5 Nm and constant recorded-scale error
  -0.00726142 rad, the existing gain12 gives +0.192944 Nm after15 seconds.
  Positive support can persist after an error sign reversal. This is a
  conditional helper calculation, not reconstructed historical telemetry,
  identified plant simulation or permission to unload the integral.

## Decision

Position encoding loss is not supported by the available evidence. Residual
control depends on retained integral history and an intentional deadband;
neither SDK output nor a successful JTC action guarantees physical arrival.
Current evidence cannot separate motor receipt, friction, real loading and
support history as causes of historical J4 under-response. Do not keep
replaying stationary logs as though that could establish dynamic performance.

No further upper-layer offsets, reference resets or relaxed arrival bounds
are proposed. No speculative gain/deadband/cap modification is proposed. The
next discriminating hardware evidence would be synchronized JTC/MIT/actual/
integral/gravity/effort traces in the separately reviewed staged experiment,
after its support and exit prerequisites are met. Stage A, full restoration,
2 mm trials and vision servo were not executed by this offline audit.

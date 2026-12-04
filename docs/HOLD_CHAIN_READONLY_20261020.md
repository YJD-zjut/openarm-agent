# Read-only holding-chain check

## Scope

No trajectory, goal cancellation, hold replacement, motor disable, controller
switch, integral reset/freeze or parameter write was sent. The existing driver
remains active. This is not stage A cancellation/hold validation.

Raw evidence: `logs/20261020_hold_chain_readonly_02.json`, 276 samples spanning
14.9857 seconds, with dynamic interfaces available in 275 samples. The initial
missing dynamic sample was excluded, not reconstructed. Maximum dynamic source
age was 0.01709 seconds.

## Observations

Across all available samples and seven joints, MIT position command equals
the JTC reference exactly. Feedforward equals applied gravity plus retained
integral within 2.8e-17 Nm. These are software send-side values, not motor
receipt acknowledgements or independently measured torque.

| Joint | Actual minus reference | Actual range | Integral |
|---|---:|---:|---:|
| J2 | +0.00495918 rad / +0.28414 deg | 0 rad | -1.0 Nm throughout |
| J4 | +0.00114443 rad / +0.06557 deg | 0 rad | 0 Nm throughout |

J2's nominal position-PD component is -0.35706 Nm. Resetting its reference to
actual on cancellation would remove that component at the instant of reset,
assuming other terms unchanged. This is not a prediction of actual net motor
torque or proof of resulting motion. J4's corresponding component is
-0.06867 Nm.

The installed PositionIntegral policy integrates only when stationary target
speed <=0.03 rad/s and 0.0015 < abs(error) <=0.08 rad. J2 is within that error
range but already at its existing -1.0 Nm limit. J4 is below the 0.0015 rad
eligibility deadband, consistent with its unchanged zero integral. No limit,
deadband or gain was modified.

Other joints changed by at most one position-code step (~0.02186 deg). Model
TCP spans were [0.3056, 0.0708, 0.0233] mm; model FK actual-minus-reference was
approximately [0.6100, -3.0575, 0.3212] mm. The observation is quiet but does
not pass the previously proposed 0.001 rad joint accuracy criterion because
of J2 and J4. Model FK is not independent physical kinematic validation.

## Finite diagnosis

This holding sample does not show a JTC-to-MIT position-target discrepancy.
J2 has a persistent static residual, not visible continued convergence during
these fifteen seconds. Its saturated integral is evidence of limited residual
compensation in this condition, not proof that saturation is the root cause.
Friction, actual load, motor-side control/receipt and physical constraints are
not separated by stationary software feedback.

No claim is made that historical J4 under-response is repaired. Current J4 is
at a different, near-hanging configuration with a much smaller reference gap;
it cannot serve as the missing commanded-response test. No new probe was sent.

Further passive waiting cannot establish cancellation safety or identify the
cause of J4's historical weak response. The next physical experiment must
retain the separately reviewed supported stage-A prerequisites; neither this
quiet trace nor operator authorization substitutes for a verified support and
exit mechanism. Do not automatically proceed to return motion, 2 mm trials,
vision servo, descent or grasping.

# Finite readout-resolution review after attempt03

Offline only. No extra goal, cancellation, parameter change or physical retry.
The failed0.35mm residual gate remains failed; no moving average, rebasing,
deadband change or increased tolerance is used to turn it into a pass.

## Remove duplicated observation weighting

The hold loop logged1029 snapshots while processing several ROS topics. There
are389 distinct actual-source timestamps over3.827859s. Repeated actual-source
stamps have identical joint positions; there is no backwards actual stamp in
the inspected trace. Count only these389 observations for the occupancy table.
ResidualDriftMonitor already ignores duplicate stamps for dwell; repeated
logging did not cause the failure or manufacture ten seconds of observation.

Offsets below are encoder-code steps relative to the first post-cancel actual:

| Joint | Code occupancy | Up/down transitions | Last offset |
|---|---|---|---:|
| J1 | -1:105, 0:284 | 79/80 | -1 |
| J2 | 0:372, +1:17 | 14/13 | +1 |
| J4 | 0:389 | 0/0 | 0 |
| J6 | -1:173, 0:216 | 75/76 | -1 |

Every inspected joint difference agrees with integer multiples of25/65535rad
to numerical roundoff (~3.6e-15 of a code). This is expected for encoded feedback,
not proof the physical joint did not move within or across an encoder bin.

## Separate later observation

The later fifteen-second recorder starts25.870928s after the last failed-hold
source sample; the intervening period is not continuously observed here. It
contains276 recorded actual samples over14.959038s, at a different sampling
rate. Its sample occupancies cannot be treated as continuous-time probabilities.

| Joint | Code occupancy, same origin | Up/down transitions | First/last |
|---|---|---|---|
| J1 | -1:69, 0:207 | 50/50 | 0/0 |
| J2 | 0:270, +1:6 | 5/5 | 0/0 |
| J4 | 0:276 | 0/0 | 0/0 |
| J6 | -1:115, 0:161 | 67/66 | -1/0 |

These recorded values alternate between neighboring codes rather than showing
sustained one-direction accumulation. They do not identify whether the changes
are physical micro-motion, measurement quantization/noise or support disturbance.
No independent displacement/force measurement is available.

## Decision, without an acceptance waiver

The failing0.366009mm is a modeled result of simultaneous single-code changes,
not evidence of a large uncontrolled displacement. J1/J2 one-code modeled
sensitivity is each~0.2273mm at this pose; J6 is~0.0631mm. However the unchanged
0.35mm instantaneous criterion has NOT passed. Do not certify supported or
unsupported physical holding or ignore the measured boundary.

There is no evidential reason to repeat identical cancellation trials, increase
gains or add upper-level offsets based on this trace. Owned cancellation and
reference reset were observed; the remaining hold precision is unresolved at
the available readout resolution. This quiet, supported, near-hanging test does
not validate historical J4 dynamic response at the observation pose.

Next work should be a bounded review of one J4 response comparison, not another
full-arm return or image/Jacobian trial. No such movement is enabled by this
document. The full hold-acceptance failure remains a prerequisite issue to
address explicitly before any new motion approval, not silently overridden.

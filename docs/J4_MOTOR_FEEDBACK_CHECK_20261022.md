# J4 Motor Feedback Inspection

This inspection uses existing CAN captures only. No new robot motion, CAN
query, enable/disable, controller switch, compensation or parameter write was
performed. The existing baseline driver remains running. The request for
photos of J4, cable routing and the physical support contact is outstanding.

## Motor Feedback Evidence

Raw J4 RX payload motor IDs match 4, and status nibbles are 1 throughout all
four response intervals. Temperature fields in the available complete captures
are MOS 30-31 and rotor 28-30; report these as firmware/SDK fields, not independent
temperature measurements or a certified operating-temperature check.
No fault state is reported in these records; absence of a reported fault does
not exclude mechanical resistance, load interference or firmware limitations.

Each received J4 frame is compared with the most recent preceding TX echo
within 25 ms. Decode the commanded gains, position, velocity and feedforward,
and evaluate Kp*(q_command-q_feedback)+Kd*(v_command-v_feedback)+feedforward.
Compare this host estimate with the decoded motor effort field.

| Trial | Paired frames | Mean absolute difference Nm | Correlation |
| --- | ---: | ---: | ---: |
| Cartesian 03 | 799 | 0.02068 | 0.99781 |
| J4 positive | 799 | 0.02440 | 0.99619 |
| J4 negative | 799 | 0.01867 | 0.99956 |
| Supported baseline negative | 800 | 0.02579 | 0.99685 |

The first RX frame in each response interval has no preceding TX INSIDE the
selected interval and is not paired. No missing data is interpolated. There
are no special motor enable/disable/zero packets in the selected intervals.

This strongly supports reported motor-control effort responding to the
command, even when its encoder position stays still. It is not evidence of
independently measured shaft torque, calibrated torque constant, gearbox
output torque or absence of mechanical obstruction. Quantized, asynchronous
command/state samples are only an approximate torque reconstruction.

## Encoding And Evidence Limits

Use the historical corrected-profile readback:
`logs/motor_codec_20261020/right_matching_profile_01.json`, motor4
CTRL_MODE=1, PMAX=12.5, VMAX=10, TMAX=28.
The earlier `20261020_right_motor_encoding_parameters_02.json` intentionally
contains the original VMAX expected=8/value=10 mismatch; the new checker
rejects that mismatched profile rather than silently declaring it matched.
This is the already identified and corrected velocity-codec issue, not a newly
discovered cause of current poor tracking. No fresh parameter read was made.

The existing raw-parameter tool refuses to coexist with the active driver.
Its guard was not bypassed; the driver was not stopped solely for this check.

## Mechanical Question Still Open

The same symptoms can arise if an operator's hand, a fixture/support contact,
a taut cable/cover, joint collision/limit, transmission resistance or real
load holds J4 while control effort changes. Without an independent view of
those contacts and support forces the logs cannot select one cause. Support
force can confound motion diagnostics even though support is required for
handling risk; do not call it a clean unloaded test.

Next inspect the actual J4 region, cable route and support contact using the
requested photos/current visual information. Do not force an enabled joint,
remove support abruptly, stop the drive automatically or deploy the integral
candidate to overcome an unexamined physical restriction. If the visible
installation is clear, further motor/mechanical testing needs a separately
bounded plan rather than additional upper-level compensation.

## Reproduction

Checker: `scripts/check_j4_motor_response_offline.py`.
Machine-readable result: `logs/20261022_j4_motor_feedback_review_01.json`.
Focused regression tests: `tests/test_j4_motor_feedback.py`.
No successful repair, mechanical root-cause finding or readiness for visual
servo/automatic grasp is claimed by this inspection.

Later clarification: the operator reports no mechanical-structure issue and
confirmed no contact for a subsequent hanging-pose baseline/J4 test. See
`docs/J4_NO_CONTACT_TRIAL_20261022.md`. That run still shows late motion, so
do not attribute the remaining defect solely to hand support or keep the photo
request as a prerequisite for all further work. Physical mechanisms remain
unidentified, not independently excluded by a report or by software FK.

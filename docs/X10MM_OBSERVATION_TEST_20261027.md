# X+10mm Observation Test

## Execution

Operator approved one positive-X air test. Same deployed library, Kp/Kd,
zero feedforward and no integral changes; no camera, descent, gripper action,
reverse or automatic return. Driver PID9043 retains the final command.

Preparation passively verified library and retained-sender hashes, stable
feedback/reference and the existing command start. The old six IK waypoints
were reused exactly: fixed command orientation and base-frame X+10mm from
the existing command FK. Actual joints were used only for measurement and
safety review, not to reset the support reference.

The initial precheck rejected comparison to the previous observation endpoint:
J5 had changed +0.17486 degrees while commands remained unchanged. Evidence:
`logs/x10mm_precheck_20261027.json`. This weakens any long-term immobility claim
from the preceding ten-second check. An independent five-second passive check
was stable; preparation then verified another five-second stable window
against that current feedback snapshot with the same 0.003rad condition.
Historical drift was retained rather than removed from the report. Motion
envelope, stale-feedback and baseline-stability limits were not increased;
no control target reset occurred.

The existing motion script rechecked its command and translated actual model
paths, then checked a five-second stationary FK baseline. Its model review
was amended to use recorded left-arm angles when present instead of default
scene angles. Those left angles came from today's disabled snapshot, not a
new live left measurement; camera/bracket and real obstacles were not newly
measured by these model checks.

## Measured Results

Source: `logs/x10mm_observation_repeat_20261027/` contains plan, preflight,
raw CAN capture, full sampled result and numeric analysis.

| Metric | Result |
| --- | --- |
| Encoded command FK displacement | [+9.914, -0.080, -0.140] mm |
| Actual encoder/FK displacement | [+3.949, -1.776, +0.972] mm |
| Actual orientation change | 0.769 degrees |
| First observed X response exceeding 0.5mm | 4.923 sec after ramp start |
| Movement phase | 15.746 sec |
| Post-publisher ten-second span | [0.130, 0.106, 0.084] mm |
| Post-exit mean endpoint drift | approximately [0.000, +0.001, 0.000] mm |

Response time is measured during a segmented ramp, not latency to a full
instantaneous 10mm step. Baseline means and final two-second hold means were
used for displacement; post-exit drift compares first and last two-second
means. These quantities use software FK, not external physical measurements.

| Joint | Encoded command change (deg) | Actual change (deg) |
| --- | ---: | ---: |
| J1 | +1.246 | +0.984 |
| J2 | -1.683 | -0.219 |
| J3 | +0.066 | -0.262 |
| J4 | -2.929 | -1.049 |
| J5 | +0.546 | +0.480 |
| J6 | +1.508 | +1.508 |
| J7 | -0.372 | -0.042 |

## Interpretation and Stop Point

The actual X response is positive but significantly attenuated with cross-axis
motion. J6 increment tracks well in this particular trial, despite its static
reference error. J2/J4/J7 increment tracking is weak and J3 changes opposite
to its tiny command change; this does not prove an isolated hardware fault or
sign-encoding bug. Actual versus command trajectories remain different.

The previous all-arm+10% trial produced X+6.227mm, but gains and actual starting
states are not identical. Do not interpret this single repeat as a controlled
gain comparison or use 10/3.949 as a compensation factor.

The result supports coarse motion and short-term stopping, not reliable
Cartesian task increments or readiness for visual servoing/ACT execution.
No additional test was automatically executed. The finite next diagnosis
should inspect existing J2/J4 command, actual and reported effort traces and
their absolute tracking errors, without more J6 gain sweeps or upper-layer
compensation. Further motion requires a separately agreed test.

The model-only MoveIt process was stopped after the test; its known teardown
segfault recurred after model checks, separate from the running hardware.

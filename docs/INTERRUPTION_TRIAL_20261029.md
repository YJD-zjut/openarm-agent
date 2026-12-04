# Forward Position Interruption Trial

User approved only the first two seconds of the previously model-screened
12-second first air segment, then a 10-second passive observation. Camera and
mount were removed; no table/obstacle was reported in the motion area. No
second segment, gripper, descent, return or automatic retest was sent.

Evidence: `logs/vmax10_interruption_trial_20261029_01.json`. Right hardware
uses the isolated VMAX10/left-inactive-write-guard candidate. Left feedback
was monitored passively; no left command frames, stale/disabled right feedback,
left motion beyond the software gate or tracking guard fault was reported.
The guarded sender finished the observation without reporting a fault. This
does not establish physical metrology or general emergency-stop behavior.

| Right J4 encoder-derived angle | Degrees |
| --- | ---: |
| Before trial, reference / actual | 6.000 / 6.000 |
| At publisher stop, reference / actual | 8.076 / 7.202 |
| After 10 seconds, reference / actual | 8.076 / 7.508 |

After target updates stopped, J4 advanced approximately0.306 degrees, almost
all within the first two seconds; it retained approximately0.568 degrees of
reference-minus-actual error. The 10-second J4 range was0.328 degrees.
The other joints changed by at most0.022 degrees between the first and last
recorded post-publisher samples. Raw encoder quantization is about0.022
degrees. These values are motor feedback, not independent physical tracking.

Conclusion: ceasing publication does not stop motion immediately; the retained
reference can produce additional motion. A stationary last reference and an
absence of a monitor fault are not proof of arrival or an emergency stop. This
single low-pose test does not validate an interruption at other poses, speeds,
loads or feedback failure. No new target, disable, automatic reset, or next
segment was sent afterward; the controller retains its last reference.

## Offline Whole-Arm Replay

Run `scripts/analyze_interruption_trial_offline.py` against the saved capture.
Using encoder values and the stock software FK, the trial's total actual TCP
change was approximately [9.79, 2.20, 0.19] mm. Of this, after publishing
stopped it changed approximately [1.97, 0.73, 0.04] mm (norm about 2.10 mm).
The final FK reference minus actual was [11.80, 0.76, 0.34] mm (norm about
11.83 mm). The joint snapshots use the first or last available sample per
motor, not precisely synchronized physical measurements. The path was an
interrupted joint-space approach, not a commanded pure-X trial; these numbers
do not establish XY servo accuracy or physical geometry.

Final command-minus-actual errors for J1..J7 were approximately
[0.63, 0.22, 0.26, 0.57, -0.39, 0.68, 0.48] degrees. J4 supplied most of the
post-publication movement in this particular low-pose trial, but no claim is
made that J4 alone caused the remaining task-space tracking error.

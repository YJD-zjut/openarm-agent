# J4 Kp One-Cycle Comparison

Only J4 Kp changed from 48 to 52.8. Kd, other gains, SDK, geometry,
joint zeros, TCP, force limits and compensation logic were not changed.
The candidate was built in `generated/stage3_kp_j4_20261026/` and cold-loaded
at the low posture with operator support. Its library hash and transmitted
MIT gain encoding were checked; encoded J4 Kp is 52.7473 due to quantization.
Eight seconds of independent low-pose feedback observation passed before motion.

Both trials used identical starting command reference, six IK waypoints,
five approximately 3-second segments, 10-second endpoint observation,
and 10-second observation after destroying the command publisher.
The sender constructor's 3-second message describes a segment, not the entire
approximately 15.8-second command path. No automatic reverse motion was sent.

| Feedback/FK Metric | Kp 48 | Kp 52.8 |
| --- | ---: | ---: |
| Requested X command | +10 mm | +10 mm |
| Actual X change | +4.567 mm | +2.086 mm |
| Actual Y change | -1.161 mm | -0.830 mm |
| Actual Z change | +2.889 mm | +1.936 mm |
| Actual J4 change | -0.656 deg | -0.546 deg |
| Rotation change | 1.364 deg | 1.621 deg |
| First observed X above 0.5 mm | 2.39 s | 11.27 s |

The new trial's late post-publisher-exit mean minus early mean is approximately
[-0.0014, -0.0065, +0.0004] mm. This short interval does not establish long-term
stability: before the cold switch, an unchanged command accompanied a later J7
change of about 1.55 degrees. The first return-low attempt was refused before
motion. After 12 seconds of stable read-only feedback, its new starting state
and return path were checked again, with both attempts retained in logs.

There is no evidence of improved tracking in this single Kp comparison.
However, actual starting FK positions differed by approximately
[2.220, 1.108, 1.055] mm, and each setting has only one trial. Friction/history,
initial equilibrium, and multi-joint effects are not controlled well enough
to attribute the observed difference solely to Kp. Do not infer that all Kp
increases worsen response or escalate gains based on this result.

All displacement numbers above are encoder/model-FK estimates, not independent
physical measurements. Grasping, visual servo and grasp descent remain untested
under this candidate. The candidate remains active at its final command;
there was no automatic hot rollback or drive disable.

Evidence: `logs/x10mm_probe_20261026_154435/`,
`logs/x10mm_kp52p8_20261026_155536/`, and
`generated/stage3_kp_j4_20261026/DEPLOYMENT_STATUS.json`.

## Seven Arm Gains Plus 10 Percent

After the operator power-cycled the robot, the seven arm Kp values were changed
to [66, 66, 60.5, 52.8, 13.2, 13.2, 13.2] in an independent workspace.
J4 was not compounded above 52.8. Gripper gains, Kd and all other hardware
source contents remain unchanged. All seven transmitted Kp fields were checked.
Only the right arm was activated; the left arm remains unconfigured.

The arm restored the same observation command through the screened ready path.
The first attempted probe sent no movement: its 5-second baseline spanned
approximately 2.33 mm in X and 2.43 mm in Y. A further 20-second read-only
observation was stable to approximately one encoder tick; a separate trial was
then run from the new baseline without changing thresholds or deleting evidence.

| Feedback/FK Metric | Original | J4 Only +10% | Seven Arm Kp +10% |
| --- | ---: | ---: | ---: |
| Actual X displacement | 4.567 mm | 2.086 mm | 6.227 mm |
| Actual Y displacement | -1.161 mm | -0.830 mm | -0.404 mm |
| Actual Z displacement | 2.889 mm | 1.936 mm | 1.037 mm |
| Actual J4 displacement | -0.656 deg | -0.546 deg | -1.180 deg |
| Orientation change | 1.364 deg | 1.621 deg | 0.980 deg |
| First X response above 0.5 mm | 2.39 s | 11.27 s | 8.16 s |

The command path and approximately 15.8-second sending duration were identical.
All-arm scaling improved endpoint amplitude and reduced cross-axis motion in
this one trial, but latency was not improved relative to the original trial.
The last post-publisher-exit mean differed from its first mean by approximately
[0.00003, 0.00134, -0.00003] mm. These sub-tick averages indicate no discernible
drift in that 10-second window, not micrometer physical accuracy or long-term
stability. Starting equilibria and friction history still differ across trials.

Current runtime remains the all-arm +10% candidate, holding the final X target.
There was no automatic gain escalation, reverse movement, or rollback.
Grasping is not validated by these results. Evidence:
`logs/kp_all_110_restore_20261026/`,
`logs/x10mm_kp_all110_20261026_160343/`,
`logs/x10mm_kp_all110_stable_20261026/`.

## Approved Reverse Test

With the all-arm +10% gains unchanged, the forward command waypoints were
reversed once, with a fresh actual baseline and independent endpoint checks.
Command FK X displacement was -10mm; CAN-encoded FK displacement was -9.914mm.
Actual feedback/FK change was [-2.786, -0.920, +1.708]mm, orientation change
0.379 degrees. First negative X response above 0.5mm occurred at 12.64 seconds
along the approximately 16.1-second command ramp, not 12.64 seconds after
the full target was commanded. The 10-second post-publisher-exit drift was
approximately [0.009,-0.007,+0.006]mm, below discernible task-scale movement.

| Joint | Forward Actual | Reverse Actual | Reverse Command |
| --- | ---: | ---: | ---: |
| J1 | +0.940 deg | -0.173 deg | -1.266 deg |
| J2 | -0.809 deg | +0.809 deg | +1.677 deg |
| J4 | -1.180 deg | +1.137 deg | +2.923 deg |
| J6 | +1.300 deg | -0.046 deg | -1.526 deg |

Thus the current one-pair evidence does not support attributing Cartesian
direction asymmetry solely to J4: J1 and J6 show markedly smaller reverse
response, whereas J2 and J4 have similar actual magnitudes in both directions.
Friction, loading, motor-side control, and history are not distinguished here.
No further gain change was made. Returning to the original command did not
restore the same feedback pose: endpoint FK difference from forward baseline
was [+3.440,-1.325,+2.745]mm. Do not treat that return as proof of repeatability.

Evidence and command/feedback CSV curves:
`logs/xminus10mm_kp_all110_20261026_161219/`; plotted comparison:
`direction_response.png` in the same directory.

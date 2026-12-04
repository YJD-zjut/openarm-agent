# Completed supervised measurement, no zero write

Source: `logs/official_measurement_20261103_112720.jsonl`.
The measurement_completed event confirms the right-v1 sequence finished without
a paused_fault event. Seven arm joints and the gripper were measured. No
persistent zero write occurred; contact is not independently proven hard-stop
geometry, and measurements are single-direction/single-run rather than
repeatability-validated calibration.

Approximate last feedback at each completed contact, degrees:

| Motor | Contact angle |
| --- | ---: |
| J1 | -82.106 |
| J2 | -11.049 |
| J3 | +90.368 |
| J4 | -0.076 |
| J5 | +90.608 |
| J6 | +45.779 |
| J7 | +90.411 |
| Gripper | +1.475 |

These were reconstructed from the last logged feedback before the next stage
checkpoint, not dedicated repeated contact snapshots. Do not blindly apply
the returned deltas as zero offsets: search deltas start after a 3-degree
backoff, not at the initial arm pose assumed by the legacy delta calculation.

Last logged actual arm angles: [-2.415,-1.082,+0.732,-0.142,+0.754,+0.623,+0.339].
Last logged command angles: [-2.127,-1.049,+0.368,-3.326,+0.630,+0.779,+0.411].
J4 ends with about 3.18 degrees of negative reference preload against its lower
stop. Retaining this vector is not acceptable as an unloaded final rest pose.
The operator was instructed to support/brake and explicitly disable, not reset
the reference while loaded. Fix the final relative J4 return before another
full sequence; do not blindly subtract 90 degrees from a measured pose that
has not itself reached the preceding +90-degree reference.

The full measurement succeeded, but safe terminal reference placement and
repeatable per-joint zero estimation remain distinct unvalidated steps.

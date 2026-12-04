# Offline Target Semantics and MIT Analysis

No robot commands or runtime parameter changes were made by this analysis.
Sources are the forward/reverse20mm captures documented in
`OBSERVATION_X20MM_20261027.md`. Original records remain unchanged.

## Correction to the Initial Interpretation

The20mm label is retained-reference FK displacement, not a target20mm from
actual TCP. Initial static tracking error was nonzero. For each joint:

`target - initial_actual = reference_increment + initial_reference_error`

| Reverse joint | Reference change deg | Target relative to initial actual deg | Actual change deg | Final reference error deg |
| --- | --- | --- | --- | --- |
| J1 | -2.492 | -0.022 | -0.507 | 0.485 |
| J2 | 3.388 | 3.366 | 2.098 | 1.268 |
| J3 | -0.131 | -0.699 | 0.000 | -0.699 |
| J4 | 5.945 | 5.786 | 4.233 | 1.553 |
| J5 | -1.027 | -0.153 | -0.240 | 0.087 |
| J6 | -3.060 | -1.355 | -1.352 | -0.003 |
| J7 | 0.656 | 0.131 | 0.042 | 0.089 |

J6 nearly reached its absolute reverse target. J1/J5/J7 also had much smaller
actual-to-target requirements than their reference increments. Their smaller
reverse excursions cannot be called failure to execute the whole reference
increment. The8.284mm actual round-trip discrepancy remains: the same reference
did not reproduce the original actual endpoint. J2/J4 residual errors and J3's
unresolved response are concrete remaining limitations, not a repaired chain.

Reverse target TCP relative to actual starting TCP was
[-12.406,-0.380,+8.549]mm, not[-20,0,0]mm. Final actual minus target was
[+3.627,+2.126,-2.731]mm. Forward target relative to actual start was
[+21.747,-2.635,+8.847]mm, also not a purely actual-horizontal displacement.
These are software FK quantities, not external physical measurements.
They separate reference semantics from tracking error; neither supports a
universal scalar X correction. No reference was reset or support removed.

## MIT Evidence

`scripts/analyze_mit_tracking_offline.py` now retains execution phase names,
separates P/D/FF tail terms and reports actual-to-target semantics. Added three
regression cases;19 focused offline tests passed. Only offline code changed.

New evidence files in both test directories: `mit_analysis_v2.json` with source
hashes. Reverse directory also has `target_semantics_pair.json`. Prior output
and all raw logs were retained.

- Forward47701 paired feedback frames,13 rejected as unpaired/stale; reverse
  47187 paired,11 rejected. Pairing limit25ms; largest paired gaps13.33/11.75ms.
- Paired motor states all1. No special enable/disable/reset commands found.
- Encoded per-joint Kp/Kd stayed constant. Velocity command code stayed2047,
  the SDK quantized-zero representation. A small negative decoded value does
  not imply an intentionally requested negative speed.
- J1 reverse error stayed positive, approximately2.470 ->0.486deg. P declined
  2.842 ->0.559 SDK units, FF4.259 ->4.048. A decreasing reference here did
  not produce negative P. Net torque sign alone cannot predict movement
  direction against gravity and friction.
- J6 reverse error1.705 ->approximately0deg; P0.429 ->approximately0;
  FF stayed-0.0122 SDK units. This is consistent with reaching its target,
  not ignoring a required3.060deg actual movement.
- J2 reverse endpoint error1.268deg: P1.459 plus FF1.543 SDK units.
  J4 endpoint error1.552deg: P1.571 plus FF1.347. Residual errors persisted
  through endpoint holding despite continued commands.
- Reported effort followed broad PD+FF trends. It is not independent shaft
  torque. SDK range assumptions and historical J3/J4 VMAX uncertainty limit
  interpretation. No current limit, mechanical fault, friction magnitude or
  gravity-model error is proved. Feedback pairing does not prove absence of
  all CAN drops or hidden firmware behavior.

## Bounded Next Work

Do not repeat with a scalar correction, larger amplitude or new gains.
Compare an actual-TCP-relative desired displacement against the current
reference-relative target offline, including resulting command discontinuity
and support implications. This is not authorization to reset reference to
actual, remove support, or send a new IK target. Any proposed physical test
must use an explicit target convention and independently check endpoint error,
actual displacement, stopping and repeatability. Keep coarse task motion and
fine local servo as separate acceptance questions. Do not deny historically
successful coarse motion or declare fine control ready from these results.

# J4 Torque History: Offline Findings And Candidate Review

No new robot motion, CAN query, runtime parameter write, control rebuild or
deployment was performed in this follow-up. Existing holding control remains
unchanged. This is not a declaration that tracking has been repaired.

## Reproducible Evidence

- Inputs: `20261022_task_motion_x_plus2_02.jsonl`,
  `20261022_task_motion_x_plus2_03.jsonl`, `20261022_j4_only_01.jsonl` under logs.
- Output: `logs/20261022_j4_torque_history_02.json` (original analysis also kept).
- Analyzer: `scripts/analyze_j4_torque_history.py`.
- Native fixture: `tests/native_j4_integral_replay.cpp`, includes the existing
  hardware `PositionIntegral` header unchanged, with no ROS/socket dependency.
- Regression tests: `tests/test_j4_torque_history.py`.

The native fixture constructs the known initial integral through the public
update API using artificial preload history, then replays recorded target,
actual and source-time samples. That preload is not asserted as historical
robot motion. Duplicate dynamic-source stamps are removed, not filled in;
gaps over 50 ms reject replay. Available telemetry is sampled below the full
hardware update stream, so exact per-update reproduction is not claimed.

| Trial | Initial J4 I Nm | Observed I range Nm | Native replay maximum error Nm |
| --- | ---: | ---: | ---: |
| Cartesian 02 | 0 | 0 to 0.349 | 0.000633 |
| Cartesian 03 | 0.350 | 0.350 to 0.660 | 0.000858 |
| J4 only 01 | 0.660 | 0.538 to 0.707 | 0.001109 |

## Confirmed Software Behavior

1. Host feedforward equals applied model gravity plus integral within floating
   precision in all three records. No separate hidden effort command is visible
   in this accounting. Position PD is implemented inside the motor protocol;
   it is not missing merely because it is absent from feedforward.
2. J4 model gravity never exceeds 0.211 Nm here, well below its 3.5 Nm cap.
   Gravity variation is smooth and small (spans 0.015-0.045 Nm). This excludes
   gravity saturation in these trials, NOT an inaccurate physical load model.
3. Integral is eligible at target speed <=0.03 rad/s, position error in
   (0.0015, 0.08] rad. For a 0.006 rad move over 2.5 s, ideal zero-velocity-endpoint
   cubic interpolation peaks around 0.0036 rad/s. Apparent speeds reconstructed
   from sampled telemetry peak below 0.007 rad/s in all three runs, also well
   below that gate (these are not exact full-rate controller derivatives). Error can
   accumulate integral DURING this slow trajectory. This is what current code
   specifies, regardless of a nearby comment referring to moving targets.
4. Integral is retained inside the error deadband; reaching the target or
   canceling to measured hold does not mean zero residual supporting torque.
   It is also retained on stale feedback. Do not equate that with a verified
   stable equilibrium, or alter it to zero without support analysis.

## Why The Histories Differ

Cartesian 03, at about 6 s: J4 remains near one encoder count of displacement;
position PD is about +0.318 Nm, I about +0.650 Nm and gravity about +0.132 Nm.
After its late movement, error is about -0.001178 rad, inside the integral
deadband. I remains about +0.660 Nm instead of decreasing. That retained value
is then the initial condition of the separately approved J4-only trial.

J4-only 01: I begins at +0.660 Nm, rises to +0.707 Nm and actual motion begins
near 1.95 s. After overshoot, error is about -0.002392 rad. I decreases at
approximately 12 * error = -0.02871 Nm/s while q stays at the same encoded
overshot position. At 8 s I is still about +0.538 Nm. This behavior is consistent
with existing integral arithmetic interacting with breakaway/load behavior.
It does not independently identify friction, true load torque, firmware
position gain accuracy or a particular mechanical defect.

An important scale comparison: retained I changes by several tenths of Nm
between trials; the entire incremental J4 PD term for a motionless 0.006 rad
command with Kp=60 is only +0.36 Nm. Thus stored support state is not negligible
relative to the incremental command. It must be logged and cannot be hidden
behind a Cartesian scale correction. Different pose, wrist commands and
initial integral changed together, so causality has not been isolated.

## Cancel Accounting

| Trial | Last position PD before cancel Nm | First observed hold PD Nm | I before / after Nm |
| --- | ---: | ---: | ---: |
| Cartesian 02 | +0.1997 | 0 | 0.3489 / 0.3497 |
| Cartesian 03 | -0.0707 | 0 | 0.6601 / 0.6601 |
| J4 only 01 | -0.1435 | 0 | 0.5378 / 0.5369 |

The before/after samples are not atomic; small I differences reflect intervening
updates. Cancel can remove either supporting positive PD OR braking negative
PD. Preserving gravity and I alone therefore does not prove torque continuity
or future immobility. The measured ten-second hold windows remain useful finite
observations, not a general stop guarantee. Reported effort and inferred PD/D
are motor telemetry/host calculations, not independently calibrated net torque.

## Two Small Candidate Changes, Not Deployed

Both candidates retain initial supporting I and existing gain/cap/slew values.
They are evaluated on FIXED recorded q, not on a simulated or identified robot.
They must not be presented as predicted positions, stability tests or validated
improvements.

| Candidate | Fixed-input result | Decision |
| --- | --- | --- |
| Integrate only after reference becomes stationary | Removes about 0.079 Nm of accumulation in both Cartesian records, 0.034 Nm in J4-only by 8 s | May reduce extra transient torque, but also removes torque before an already delayed breakaway. Cannot claim better onset or safe support. Do not deploy alone. |
| Lower J4 error deadband to two position codes (0.000763 rad) | Allows slow unwinding of the -0.001178 rad overshoot; Cartesian 03 final I is about 0.638 instead of 0.660 Nm on the fixed trace | Does not remove the earlier 6 s delay; permits integration at smaller errors too. Not a standalone cure, not deployed. |

In J4-only, the lower-deadband counterfactual final I is about 0.540 rather than
0.538 Nm because additional earlier accumulation and later unwinding both
matter. This specifically contradicts assuming that lowering deadband must
monotonically reduce overshoot. The changed physical response is unknown.

## Limited Repair Decision

Do not deploy either candidate merely because its recorded-input calculation
passes tests. Do not add a Cartesian correction factor, clear I, increase caps,
switch controllers or resume visual servo. Existing evidence supports a J4
support-state/position-loop interaction, not a selected safe gain or unloading
rule. The physical mechanism is still not uniquely identified.

No more identical Cartesian tests are useful at this point. Before a live
control-policy change, the remaining finite question is J4 direction-dependent
breakaway/load behavior with the existing support state explicitly measured.
One separately reviewed negative J4-only command of the same magnitude, if
approved and geometrically/physically supported, could distinguish a symmetric
response from history/direction dependence; it is NOT authorized here and
must not be used to tune gains by trial-and-error. A mechanical/cable inspection
can also inform that question, but no automatic power-off or manual forcing of
an enabled joint is proposed.

The current result is a narrower diagnosis and rejection of two unjustified
standalone fixes, not completion of reliable relative-motion control.

Verification: 76 related Python/native-replay regression tests passed. These
test evidence accounting and offline eligibility behavior, not physical safety
or stability of a changed controller.

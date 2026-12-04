# Paired Tracking Diagnosis

Offline only. Sources: `vmax10_actual_x20_joint_analysis_20261029.json` and
`vmax10_reverse_x20_joint_analysis_20261029.json` under logs. The parser uses
the read-back right J3/J4 VMAX10 profile. No new robot commands or tuning.

Compare original pre-forward state with final reverse state: references return
within encoding resolution, but actual joint offsets and torque telemetry do
not. These are not identical full-arm actual configurations, so exact physical
friction or load cannot be identified by subtraction.

| Joint | Initial error deg | Returned error deg | Initial / returned FF, SDK units | Initial / returned effort telemetry |
| --- | ---: | ---: | --- | --- |
| J1 | 2.019 | 0.984 | 3.969 / 4.022 | 6.237 / 5.102 |
| J2 | 1.246 | 1.224 | 1.569 / 1.543 | 2.943 / 2.902 |
| J4 | 1.552 | 1.508 | 1.388 / 1.361 | 2.932 / 2.876 |
| J5 | 0.874 | 0.284 | -0.0415 / -0.0415 | 0.150 / 0.0124 |
| J6 | 1.180 | -0.022 | -0.0122 / -0.0122 | 0.387 / -0.032 |

The same position reference with nearly unchanged modeled FF does not select
a unique actual equilibrium. History/direction-dependent static behavior is
supported. Friction, transmission hysteresis and limited stiffness are plausible
shared explanations, not individually proven faults. Existing gravity feedforward
alone does not explain all offsets. Telemetry approximately follows PD+FF;
neither physical shaft torque nor internal current reserve is measured.

Reverse paired feedback gaps were at most13.5ms, state codes1, maximum reported
MOS/rotor values31/34 across selected joints. Twelve feedback frames did not
have an eligible preceding command within25ms. This does not show a gross
transport failure or reported temperature alarm, but does not exclude all
firmware limiting or bus issues. No transmitted field saturation conclusion
should be confused with absence of internal current saturation.

## Finite Decision

End unchanged forward/reverse trials; no more JTC success-flag or timing edits,
no Cartesian reciprocal scaling and no integral/friction deployment. The VMAX
encoding discrepancy was real and corrected in isolation but did not remove
tracking error. Loaded actual response, not a global hand-eye transform, is the
present problem. No justification exists here to modify URDF/TCP/zeros.

This dataset does not identify a safe effective numeric gain or a calibrated
friction term. Before selecting a one-variable gain candidate, verify the
applicable drive output/current limits and bound the support change at measured
state; the present unknown register semantics remain a limitation, not evidence
of a failed drive. A stationary matched-pose comparison would be more useful
than new unmatched XYZ trajectories, but requires its own narrowly scoped plan
and operator approval. No further physical test is authorized by this report.

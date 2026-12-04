# J2/J4 Offline Tracking Diagnosis

## Scope and Reproduction

No robot command, CAN query, controller transition or parameter change was
performed. Analysis reads the saved capture only. The previously active
hardware process was not stopped and its retained target was not changed.

New offline utility: `scripts/analyze_mit_tracking_offline.py`.
Decode/pairing tests: `tests/test_analyze_mit_tracking_offline.py`, five passed
with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /usr/bin/python3 -m pytest -q` followed
by that test path. Output:
`logs/x10mm_observation_repeat_20261027/mit_tracking_offline.json`.

The tool pairs each feedback frame with its preceding same-motor command
within 25ms. It decodes transmitted Kp/Kd, velocity/feedforward codes, position,
feedback effort/state and reported temperatures. Effort is SDK-scaled
telemetry, not independently calibrated shaft torque.

## Key Finding: Decreasing Reference Is Not Negative Drive

| Quantity | J2 | J4 |
| --- | ---: | ---: |
| Command increment | -1.683 deg | -2.929 deg |
| Actual increment | -0.219 deg | -1.049 deg |
| Initial command-minus-actual error | +2.841 deg | +3.432 deg |
| Final command-minus-actual error | +1.377 deg | +1.552 deg |
| Final command minus initial actual | +1.158 deg | +0.503 deg |
| Fraction of motion with positive position error | 100% | 100% |
| Baseline reported effort, SDK units | +3.201 | +3.139 |
| Final-hold reported effort, SDK units | +1.517 | +1.401 |
| Final-hold PD estimate, SDK units | +1.570 | +1.422 |

The reference decreased but remained above actual throughout. Therefore the
P term remained positive: the requested change reduced positive support,
not a tested switch to negative commanded effort. The matching downward
effort trend and negative actual motion are consistent with changed loaded
PD equilibrium. They do not prove gravity alone, measure friction, or exclude
drive/current limiting. Calling this a failed negative-torque motor test
would be incorrect.

All selected command velocity and feedforward fields were code2047 (the SDK's
truncated encoding of requested zero), with constant Kp/Kd. The active write
path passes DEFAULT_KP, DEFAULT_KD, pos_commands_, vel_commands_ and
tau_commands_ to mit_control_all; this restored chain has no host gravity
feedforward or position integral. Observed feedback effort broadly follows
the PD estimate: mean absolute difference during motion is 0.05485 for J2
and 0.01850 for J4 in SDK units. This is consistency evidence, not independent
torque validation or proof of sufficient torque reserve.

J2's assumed VMAX/TMAX are45/54, J4's8/28 from the tested SDK. Historical J4
VMAX readback was10, not8, so its velocity/damping reconstruction has that
known scale uncertainty. Position and positive-error conclusions do not
depend on VMAX. No fresh register read was performed beside the driver.

## Why More Waiting or J6-Only Tuning Is Unsupported

The saved hold and post-publisher-exit phases have constant J2/J4 encoder
positions despite residual position errors. This was not merely a controller
success flag observed before settling. More waiting within the already
recorded ten-second windows did not eliminate the error.

Both J2 and J4 supplied8273 paired frames, state1 only; maximum paired feedback
gaps were7.20ms and7.23ms. No special enable/disable/zero commands appear in
the capture. Maximum reported MOS/rotor values were28/28 for each. The capture
does not show a gross feedback gap or state fault, but cannot exclude internal
motor limiting without a fault code.

The old all-arm+10% forward capture and current capture end at the identical
J2 actual position, approximately0.947013rad, for the identical final reference
approximately0.971046rad. Initial J2 error differed:2.251deg previously versus
2.841deg now. Thus the different travelled distance does not by itself show
a changed motor sign or a new failure. J4 final error differs slightly between
those trials; the complete arm state and J6 gains are not identical, so this
is not a controlled causal comparison.

J6's incremental response in the current test is1.508deg against1.508deg
command increment, while its absolute offset remains approximately1.443deg.
Static error and incremental response must be assessed separately.

## Task-Space Consequences

The command FK moves approximately[9.914,-0.080,-0.140]mm; actual encoder/FK
moves[3.949,-1.776,+0.972]mm. Offline application of the entire commanded joint
increment to the actual starting geometry would yield approximately
[9.716,+0.104,-0.987]mm. This counterfactual is never sent to the robot and
does not authorize resetting the support reference. It shows that geometry
mismatch alone does not explain the missing approximately6mm X response.

At the actual start, the linearized contributions to missing X travel are:

| Joint | Missing X contribution (mm) |
| --- | ---: |
| J1 | +1.417 |
| J2 | +0.323 |
| J3 | +1.394 |
| J4 | +2.867 |
| J5 | -0.143 |
| J6 | approximately0 |
| J7 | -0.032 |

These are local Jacobian diagnostics, not independent causal or physical
measurements. J4 dominates this particular X shortfall, but J1/J3 also matter;
it is not justified to blame only J2/J4 or only J6. J3's command change is very
small and opposite-sign actual motion can reflect coupled load/state changes;
this capture alone does not establish wiring or encoder reversal.

## Bounded Recommendation

Do not repeat the same sweeps, infer a reciprocal Cartesian scale factor,
increase gains blindly, or declare visual-servo readiness. The missing layer
to evaluate is sustained load support versus position tracking in this
pure-PD configuration, not another IK offset formula. A mature, already
available load-support path may be compared after its code, initialization
and stopping behavior are reviewed; this is not approval to deploy one,
add an integral, or develop a new controller. Until such a finite comparison
is agreed, preserve current commands and logs and send no additional motion.

Root cause remains bounded but unresolved: loaded equilibrium/friction and
internal drive behavior are not separated. Software FK is not independently
verified real kinematics. No claim of complete repair is warranted.

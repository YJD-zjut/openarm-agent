# Supported Session: Baseline Restored, Candidate Not Deployed

The operator confirmed physical support and requested continuation. At the
initial inspection no ROS hardware driver was running; both CAN interfaces
were DOWN. This is a discontinuity from the earlier active-control session.
No retained software-integral state was assumed to survive it.

Actions performed:

1. Opened the existing CAN initialization terminal; CAN-FD was restored without
   sending motor enable or movement commands from that initialization script.
2. Existing state-query-only tool received all 8 motors on both buses, status 1.
   The motors were already enabled despite the absent ROS driver. No motor-off
   command was sent and no physical power-cycle was inferred.
3. With the operator's support confirmation, started the original measured-
   position-hold baseline from the previously used hardware overlay. This DOES
   enable/send holding MIT commands; it is not a globally actuator-free step.
   No return-to-zero or saved-trajectory replay was requested. Candidate,
   experimental unwind and experimental freeze were not enabled.
4. Added `--observe-only` to the existing recorder/runner: 10.2 s feedback,
   no IK planning, no action client, no trajectory goal. It rejects combination
   with `--execute`. Passive CAN capture was recorded alongside feedback.

Evidence:

- `logs/20261022_supported_review_can_init_01.log`
- `logs/20261022_supported_review_state_only_01.json`
- `logs/20261022_supported_review_baseline_bringup_01.log`
- `logs/20261022_supported_review_readonly_01.jsonl`
- `logs/20261022_supported_review_readonly_01_can.log`

Read-only results: 1,023 samples, 10.220 s source-time span, maximum joint span
0.0003815 rad, unchanged reference, no observed active goals. Model-FK fixed-
origin maximum excursion 0.370 mm, trend 0.000234 mm/s. Proposed task hold
signal criteria pass; historical 0.35 mm gate does not. This is not physical
safety certification or independent kinematic accuracy evidence.

J4 actual/reference is 0.1394293 rad in the first and last observation; integral
is 0 Nm, model gravity about 0.208 Nm. The zero integral is a consequence of
original baseline initialization, not deployment of the candidate or a separate
unloading command. Startup can change supporting PD/feedforward terms even if
positions match. Physical support force/type was not independently measured;
quiet feedback while supported does NOT prove autonomous holding torque, does
not separate gravity from friction, and is not proof of a successful repair.

The running baseline remains enabled. No isolated J4 motion or compensation-
removal experiment was performed in this follow-up. A separate confirmation
was requested for one original-configuration J4 -0.006 rad comparison, with
fresh full preflight, 8 s observation, owned cancellation and 10 s post-stop
feedback; no candidate, parameter change or automatic repetition. Current
support and different initial integral confound causal comparison, so results
must not be treated as a clean friction identification or universal tracking
validation.

## Separately Approved Original-Baseline Comparison

After the operator explicitly approved this one comparison, a fresh-preflight
J4 -0.006 rad goal was sent with the original controller and no parameter
changes. Collision-only MoveIt was restarted without action/controller bindings.
Passive capture, ownership/freshness and isolation checks remained active.

Evidence:

- `logs/20261022_j4_negative_supported_02.jsonl`
- `logs/20261022_j4_negative_supported_02_can.log`
- `logs/20261022_j4_negative_supported_02_analysis.json`
- `logs/20261022_j4_negative_supported_02_torque_review_02.json`

| Metric | Measured result |
| --- | --- |
| Initial J4 integral | 0 Nm |
| Command J4 | -0.006 rad, about -0.344 degrees |
| Final actual J4 change | -0.003052 rad, about -0.175 degrees |
| Gain | 0.509 |
| Sustained two-code onset | 3.801 s |
| Sustained half-response | 6.630 s |
| Endpoint error | +0.002948 rad, exceeds existing 0.001 rad gate |
| Other-joint maximum departure | one position code |

Direction is correct but onset, response time and endpoint accuracy are not
acceptable. No additional or prolonged goal was sent. Captured plateau targets
all match the intended codes. J4 has 801 command echoes and 801 motor feedback
frames; maximum command gap 15.271 ms, feedback status 1 throughout. No evidence
of target loss or gross cadence failure in this window.

J4 integral changes from zero to about -0.3277 Nm during the response, below
its magnitude limit. Model gravity stays near +0.193 to +0.211 Nm. Native
existing-helper replay error is below 0.000609 Nm. Thus positive retained
integral is NOT necessary for a delayed/weak response: eliminating it is not
a demonstrated cure. Required gravity/load mismatch, friction, external
support forces and motor behavior remain unseparated; manual support force
was not measured and may alter response. This is not a pure causal A/B test.

The confirmed-reversal candidate produces exactly the same integral sequence
as its disabled baseline on these fixed recorded inputs: the reversal branch
does not act when growing negative correction from zero. This is direct
evidence against treating that candidate as a sufficient tracking repair.
It remains uninstalled and unapproved for deployment. Do not add faster
unloading or higher gains to make this particular result pass.

Owned cancellation succeeded with matching UUID and terminal CANCELED. The
next 10.210 s has unchanged reference, model-FK excursion 0.263 mm and trend
0.00159 mm/s. The finite task hold signal check passes while supported; it is
not a guarantee of unsupported hold. At the final sample J4 integral is about
-0.3284 Nm and model gravity +0.1933 Nm, so feedforward is about -0.1350 Nm.
That compensation remains in the enabled original controller; it was not
cleared. Operator was told to maintain support. No motor disable, candidate
activation, controller switch or automatic release of support was performed.

Decision: stop further identical micro-motion tests and standalone reversal-
integral candidates. The remaining finite diagnosis is J4 motor/mechanical
load response versus actual support/load, not IK/global calibration. No
change to hand-eye, URDF, TCP, zeros, gains or compensation limits is justified
by this supported comparison alone.

# Stage A supported preflight: blocked before command

The operator reported support in place and approved stage A. No further support
confirmation was requested. This run performed controller listing, ROS graph
queries and twelve seconds of feedback recording only. No trajectory, cancel,
hold replacement, controller switch or parameter write was sent.

Raw trace: `logs/20261020_stage_a_supported_preflight_02.json`.
Existing `alignment.stage_a_preflight.review` was applied without relaxing its
thresholds or resetting the reference. No leading dynamic samples were missing.

- Both arm JTCs, joint-state broadcaster and gripper controllers are active.
- Trajectory command-topic publisher count: zero at graph inspection.
- Another action client is connected: `/moveit_simple_controller_manager`.
  This does not establish that it is sending a goal, but requires ownership
  review/isolation before this test. Process-name inspection alone is insufficient.
- Maximum joint span: 0.000381476 rad, below 0.0008 rad quietness bound.
- Model TCP span norm: 0.000314586 m, below 0.00035 m quietness bound.
- Maximum reference/actual gap: 0.004959182 rad, above existing 0.001 rad gate.
  J2 accounts for this gap; J4 also has 0.001144427 rad residual.
- Review result: eligible=false; execution_authorized=false.

The requested zero-displacement cancellation experiment was NOT executed.
Quietness is not arrival. Existing support does not automatically override the
reference-gap gate; deciding to study cancellation with that larger gap needs
an explicit, separately reviewed support-torque experiment rather than silently
relaxing the original zero-displacement test. At the recorded J2 kp72 this gap
represents -0.35706 Nm of position-PD support that measured-reference reset
would remove, assuming other terms unchanged.

Driver remains active in its existing holding configuration. This preflight
did not stop/disable it and does not establish cancellation safety. Do not
automatically proceed to stage B, observation return, 2 mm trials or vision
servo. Next preparation is ownership isolation and a narrowly reviewed choice
for the existing reference-gap condition, not another identical waiting trace.

## Ownership isolation follow-up

The latest observed MoveGroup status was SUCCEEDED and its log confirms a
planning-only request. No active execution was observed. JTC and execution
status publishers existed but did not deliver status samples during the query;
that absence alone is not proof that no goal exists.

Only independent MoveGroup PID10425 was stopped with SIGINT; its log shows
normal MoveItCpp deletion. Hardware PID28589 remains running. Subsequent graph
discovery found zero other right JTC action clients and zero trajectory-topic
publishers. This is not a permanent ownership lock.

Post-isolation trace: `logs/20261020_stage_a_isolated_readonly_03.json`.
The reference matches the pre-isolation sample exactly; maximum joint span is
0.02185694 deg. This three-second check assesses isolation effects, not a new
ten-second stage-A pass. J2 residual remains0.004959182 rad, J4 0.001144427 rad.

No trajectory or cancellation was sent. The remaining blocker is the original
reference-gap gate. A separately reviewed supported handoff experiment would
need explicit review of the removed J2 position-PD term (~-0.35706 Nm), retained
gravity/integral and unchanged post-cancel agreement/drift criteria. Obtain
approval of that changed experiment before sending a goal; do not silently
broaden the original zero-displacement test or claim physical success.

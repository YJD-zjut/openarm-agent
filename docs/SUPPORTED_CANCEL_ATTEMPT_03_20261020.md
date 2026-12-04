# Attempt03: owned cancellation confirmed; strict holding acceptance failed

## Scope and real commands

After user approval, one constant-reference goal with first point0s and last
point4s was sent. Goal UUID: `adea1a6f-c5df-47a2-b114-d6052fda71cd`.
One cancel request was made for that owned goal after0.5s observation.
No second goal, stage-B replacement, left-arm/gripper command, controller
switch, gain/limit/integral/model change or automatic retry was sent.

Evidence: `logs/20261020_supported_cancel_physical_03.jsonl` and subsequent
read-only `logs/20261020_supported_cancel_attempt03_after_readonly.json`.
Operator reported support in place; its forces and independent bearing
capacity were not measured by software. No unsupported holding claim is made.

## Entry and cancellation results

- Supported and final preflights passed; original zero-displacement preflight
  remains failed due to pre-existing reference gap, explicitly recorded.
- From send through the cancel reply, maximum observed JTC reference change
  relative to the sent existing reference was0rad. The previous0.2s entry
  glitch was not observed with this0s-first-point goal.
- Cancel reply: return_code0, owned UUID in goals_canceling=true.
- Terminal: status5/CANCELED, error_code0, approximately0.04671s after reply.
  Bringup log independently records cancel request and active-goal cancellation.
- After cancellation, JTC reference exactly equals the cancellation-time
  measured anchor. J2 shifts+0.004959182rad and J4+0.001144427rad from the old
  reference. This is a reference reset, not evidence the joints moved to the
  old reference, and not a geometric tracking fix.
- All seven logged integral torques remained constant during the available
  post-cancel trace. In particular J2=-1.0Nm and J4=0Nm; no integrator reset or
  freeze was issued. MIT targets match the new reference in inspected samples.

## Strict hold failure

At3.82786s of source-time post-cancel observation, the fixed-origin residual
monitor rejects modeled TCP displacement0.366009mm, exceeding unchanged0.35mm.
Joint change from first post-cancel sample:
[-0.000381476,+0.000381476,0,0,0,-0.000381476,0]rad.
XYZ model change: [-0.224360,-0.287594,+0.030246]mm.
Thus J1/J2/J6 each changed one encoder position code; maximum joint deviation
remained below0.0008rad, but the Cartesian criterion independently failed.
The result is operator_support_required, NOT successful supported holding.

The command client exited on failure without another command. A separate
fifteen-second read-only trace followed: reference unchanged, maximum range per
joint one code0.02185694deg, modeled XYZ spans [0.29244,0.29570,0.03585]mm.
No continued one-direction convergence is established in that later interval.
This trace is separated from the earlier trace by observer startup; it must
not be represented as a continuous ten-second passing hold test. No physical
displacement/force measurement was available.

## Resolution boundary, not a threshold waiver

At the cancellation posture, one position code25/65535rad corresponds in
the unchanged FK model to approximately0.22727mm for J1,0.22731mm for J2 and
0.06313mm for J6. Combined code changes can therefore exceed0.35mm without
any joint changing by more than one code. The data cannot separate encoder
quantization, small real movement and support disturbance. This neither proves
a dangerous large drift nor justifies declaring the physical hold verified.
No threshold, gain, integral allowance or torque cap was increased.

## Tests and finite decision

138 Python regressions pass in4.02s. Added recorded-data regression confirms
that owned CANCELED and exact measured-reference reset do not override the
0.366009mm residual-drift rejection. The installed-library entry test from
attempt02 remains applicable to the unmodified interpolation candidate.

The owned cancellation operation and observed0s-reference entry have now been
exercised on hardware in this supported configuration. The full ten-second
holding criterion has NOT passed; no unsupported stop or general safe-stop
claim follows. J4 small-step response has not been retested and remains open.
Do not advance automatically to stage B, restoration,2mm probes, vision servo,
descent or grasping. Repeating identical passes or tuning around a one-code
failure is not a demonstrated repair. Any next experiment must state its
discriminating purpose and retain the separate physical-safety/feedback limits.

Hardware remains active with the canceled trajectory replaced by JTC's
measured-position hold. Client exit and CANCELED do not mean motors disabled.

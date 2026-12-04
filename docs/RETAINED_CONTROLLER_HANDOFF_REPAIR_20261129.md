# Retained target handoff repair

## Evidence

Installed JTC: ros-humble-joint-trajectory-controller 2.53.1.
Read-only live parameters: set_last_command_interface_value_as_state_on_activation=true,
open_loop_control=false. No runtime parameter writes or controller transitions in this repair round.

Upstream Humble source:
https://github.com/ros-controls/ros2_controllers/blob/humble/joint_trajectory_controller/src/joint_trajectory_controller.cpp

Activation reads the command interface when configured. During first trajectory
sampling, open_loop_control=false selects state_current_ (feedback), while true
selects last_commanded_state_. For this position-only controller, the latter controls
interpolation origin; it does not remove physical feedback, hardware MIT control,
JTC tolerances or the six-dimensional outer loop.

A separate confirmed software gap: saved MoveIt plans begin at feedback, while the
six-dimensional loop retains compensated command. Publishing the former at t=0 can
remove compensation. No matched raw CAN capture spans the reported incident, so
exact attribution of this occurrence remains unproven. The prior claim that
activation necessarily initializes from feedback was too strong.

## Changes

- src/execution/retained_handoff.py: command continuity validation and construction
  of a NEW reviewed command path. Retained offset decays with quintic smoothstep;
  derivatives updated consistently and endpoint unchanged. Never silently edits
  an approved trajectory; modified path marked unapproved and requires collision/
  dynamics review. Actual feedback stays separate.
- scripts/handoff_retained_forward_to_jtc.py: dedicated reverse handoff, passive CAN
  anchor before switch and wire continuity verification afterwards. Requires
  retained activation + command-origin interpolation. Defaults to preflight only;
  does not set parameters or launch a trajectory. Failure does not attempt rollback.
- scripts/execute_reviewed_pregrasp_moveit.py: fresh JTC reference must match the
  trajectory first point before action submission; modified command paths require
  review. Thus raw switch + feedback-first trajectory cannot silently bypass repair.
- config/retained_jtc_handoff.yaml: staged configuration only, not deployed.
- tests/test_retained_handoff.py: compensation preservation, derivative continuity,
  endpoint preservation, no mutation, stale/revised path review invalidation,
  invalid input and discontinuity rejection.

Existing JTC→forward adapter retained; its physical CAN continuity validation is
still required for commissioning. No hardware library/gain/model rewrite.

## Deployment and physical commissioning still required

1. With supported/clear robot pose, deploy retained JTC settings via reviewed inactive
   controller reconfiguration (not hot library swapping), verify actual parameters.
2. Capture passive command/feedback before, during and after one target-preserving
   transition. Require no meaningful position-code target jump. Independently check
   actual joint/FK movement; do not assume command continuity guarantees no drift.
3. Prepare command-continuous NEW trajectory; recheck actual path, table, target and
   camera/bracket envelope, velocity/acceleration, using the unchanged physical limits.
4. Execute only after commissioning passes. Restore six-dimensional loop from fresh
   actual feedback and retained CAN codes, never old integral state.

This round: no motion, no switch, no runtime parameter changes, no claim of physical fix.

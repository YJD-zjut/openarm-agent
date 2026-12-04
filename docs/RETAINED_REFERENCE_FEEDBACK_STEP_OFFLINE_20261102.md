# Retained-reference feedback step: offline contract

## Deployment decision: not a demonstrated tracking repair

Subsequent algebraic replay confirmed that the actual-origin retained-delta
candidate is exactly the previously reviewed offset formula
`q_reference + q_IK - q_actual` (maximum numerical difference 2.23e-16 rad).
It is not a new solution to posture-dependent tracking error. Its apparent
pure-X actual-offset FK path assumes the reference-to-actual joint offset
stays constant, an assumption contradicted by the recorded 20 mm motions.
For the stored 10 mm candidate, command-endpoint FK minus actual-origin IK
endpoint FK is approximately [+2.90, -2.59, +12.58] mm. This is not a prediction
of physical motion, but prevents interpreting model screening as proof of
accurate actual-relative execution. Do not deploy this candidate on the basis
of the existing model checks or unit tests. No hardware movement was performed
during this algebraic audit.

This is an offline-only candidate for high, obstacle-free actual-feedback
endpoint correction. It does not publish to ROS or CAN and does not validate
physical motion, scene clearance, motor stopping or load support.

Given fresh measured joints `q_actual`, the simultaneously observed retained
position reference `q_ref`, and a fixed-orientation Cartesian goal:

1. Compute the actual-FK Cartesian error and clamp the proposed Cartesian
   step to an explicitly supplied limit.
2. Solve local continuous-seed IK from `q_actual` for that small step.
3. Set the candidate command to `q_ref + (q_ik - q_actual)`. The command is
   continuous from the retained reference; it does **not** reset the reference
   to measured joints or claim the resulting physical step is exact.
4. Reject a stale/repeated correction if the previous measured motion has not
   progressed along the previously requested Cartesian direction. Reject
   tracking-error, orientation, joint-step, cumulative-command or joint-limit
   violations. Each subsequent step must use a fresh actual state and fresh
   retained reference.

The implementation is `src/alignment/retained_reference_step.py`. It returns
`execution_allowed: false` in every result. The numerical limits have no
defaults so an eventual executor must choose and independently validate them.
It has no ROS transport, timestamps, image acquisition, workspace/collision
screen, stability monitor or safe stopping mechanism. Those are required
before any real-arm use. The `previous_actual_rad` gate assumes the caller
provides a genuinely executed previous step and fresh post-settle feedback;
it cannot establish that by itself.

Replay from the saved mid-pose sample in
`logs/fixed_air_x20_plan_20261102_variability_01.json`:

- A requested 2 mm X step would require a J4 command increment of about
  0.01220 rad, exceeding the 0.012 rad example limit; it is rejected.
- A 1 mm X candidate requires at most 0.00608 rad on any joint. Its reference
  FK step is about [+1.011, -0.034, +0.024] mm, but this predicts neither
  actual robot motion nor physical TCP accuracy.
- Replaying an unchanged actual state after that candidate is rejected as no
  progress; a simulated 0.3 mm measured X advance permits replanning from
  the new feedback and new retained reference.

This design deliberately avoids the unverified effort/position handoff.
It is not a deployable workaround for the previously observed 2 mm command
with only about 0.16 mm actual-feedback FK X response. If that poor response
persists, the progress gate must stop, not accumulate larger references.
No further hardware motion or gain change is justified by this offline test.

## Read-only live screen

`scripts/screen_retained_feedback_step.py` concurrently samples both CAN buses,
rejects stale or moving input, checks that the right position topic has no
command publisher and exactly one controller subscriber, and screens both the
command-reference path and a fixed actual-offset model path against MoveIt,
joint margins, and the current gravity-feedforward limits. It never creates a
publisher or sends a motor command. The additive timestamp/age fields in
`scripts/screen_fixed_baseline_reentry.py` support this freshness check without
changing the existing sample values.

The one read-only +1 mm X screen in
`logs/retained_feedback_step_screen_20261102_01.json` recorded 42 valid model
states, no predicted gravity clipping, right feedback/reference ages of about
9 ms, and left feedback age below 25 ms. The measured initial joint span was
at most about 0.022 degrees over the capture window. Its candidate command
increment was at most 0.00619 rad; reference-FK step was approximately
[+1.010, -0.027, +0.005] mm. The report explicitly says
`execution_allowed: false`.

Before a single high-air real step can be considered, an executor must bind a
fresh screen to the exact command, recheck state immediately before publishing,
maintain the existing right-arm support reference, monitor all seven joint
feedback channels throughout, and retire the trajectory without replacing
load support. Stopping publication retains the last target and is **not** an
instantaneous stop. Feedback loss, unexpected motion, or workspace uncertainty
cannot be treated as a successful software stop; the current screen does not
resolve those hardware-level conditions. The user must separately approve any
real motion experiment after its concrete stop/hold procedure is reviewed.

## Task-relevant 10 mm test amplitude

The 1 mm step above was an offline contract check, not a useful visually
observable real-arm acceptance test. The user selected 10 mm for the next
airborne X response test. The existing reference-origin planner now accepts
`--dx-mm 10`, and the existing recorded 8-second transport has a guarded
`--air-x10` mode; neither was used to move the robot in this phase.

The read-only screen in `logs/fixed_air_x10_plan_20261102_01.json` found 11
continuous IK waypoints, 22 valid MoveIt states, no predicted gravity cap, and
a maximum adjacent joint change of 0.00656 rad. The reference-model path is
approximately X+10 mm with near-zero Y/Z change. However, because the
retained reference and current actual state differ, the endpoint of that
reference path relative to the captured *actual* model pose is approximately
[+12.79, -2.32, +12.53] mm. It is therefore not evidence of a pure physical
horizontal 10 mm move. A fresh screen and an explicit path/stop review are
required before a real-arm test; the saved screen expires and is not motion
authorization.

For comparison only, an actual-origin +10 mm IK path was generated from the
same captured state, then each joint delta was added to the retained reference
without rebasing it. Its 11 command waypoints have maximum adjacent change
0.00661 rad and are within model joint limits. The corresponding model FK
increments are [+10.000, 0, 0] mm along the actual-offset path and
[+10.109, -0.279, +0.050] mm along the retained-reference command path. This
is a better geometric candidate for an actual-relative test, but it is still
open-loop over 10 mm and has **not** passed a fresh MoveIt/gravity screen or
physical feedback validation. The previous 20 mm test showed that actual
tracking error can change substantially along a path; these two FK predictions
do not establish its real trajectory or safe stopping behavior.

A fresh read-only screen of that actual-origin-delta construction is saved in
`logs/fixed_air_x10_actual_delta_screen_20261102_01.json`: 22/22 model states
valid, maximum reference-path orientation deviation 0.046 degrees, and no
predicted gravity clamp. The 11 command waypoints begin exactly at the retained
reference. This report also says `execution_allowed: false`. The currently
prepared `--air-x10` transport is intentionally limited to the original
reference-origin path and will reject this alternative geometry; it was not
silently reused for an untested control semantic.

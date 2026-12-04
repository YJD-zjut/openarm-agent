# Bounded discrete wrist probe

Implemented behind `--discrete-feedback` in the existing wrist Jacobian probe.
No changes to frozen detection, reference images, hand-eye, TCP, zeros, motor
PD, gravity model or integral algorithm. No hardware motion in this implementation
turn. Existing legacy/continuous modes remain unchanged and are not selected by
this flag. Conflicting execution modes are rejected.

## Command semantics

The requested TCP target is an absolute pose in the base frame, derived from
the episode's fixed actual origin. Local IK is seeded from fresh actual joints.
The next absolute joint command is previous command plus the locally solved
joint displacement, retaining the initial support offset instead of resetting
the command to measured joints. This is a bounded correction, not open-ended
velocity integration. Only one complete trajectory is outstanding at a time.

## Guards

- At most three trajectories total (initial plus two corrections).
- Maximum per-trajectory joint displacement 0.012 rad, whole vector scaled.
- Sum of infinity-norm displacements <=0.025 rad, including reversals;
  total command offset from start <=0.025 rad and actual/command gap <=0.02 rad.
- Actual local envelope: 6 mm horizontal radius, 2 mm Z, 1 degree orientation
  relative to motion start. All are model-feedback checks, not physical metrology.
- Both predicted actual path and support-offset command path checked against
  joint limits, 15 mm model envelope and MoveIt collisions before submission.
- Fresh joint and controller feedback required; stale planning seed rejected.
- Each action has a 13-second wait limit; actual target settling gets 10 seconds;
  overall local move deadline 60 seconds. Service calls/OS scheduling can overrun
  deadline observation; these are not hard real-time safety guarantees.
- Arrival requires position <=1.5 mm, Z <=1 mm, rotation <=0.5 degree for one
  second with fresh timestamps. That window must also have joint span <=0.0015
  rad, XYZ span norm <=0.35 mm and orientation span <=0.15 degree.
- A timed-out target may only receive a correction after stable feedback,
  resolved joint response and a reduction of normalized error score by >0.05.
  No response or worsening error stops, rather than increasing the command.
  If already inside tolerances without verified continuous settling, stop rather
  than issue an unnecessary correction.

## Recording and stopping

`discrete_tracking.json` records intended commands before submission, actual
states, and each attempted round; existing JTC response traces and probe status
are retained. After success, the recorder obtains a NEW frame and validates
actual pose again at exposure. A rejected move generates no accepted mapping
sample. Nothing here generates policy action labels or enables grasp descent.

On an in-flight action error, request cancellation. Cancellation or stopping
the program does not independently prove physical stopping; the driver can keep
tracking the last hold command. Do not reset the load-supporting reference as
an improvised emergency stop. This is a guarded research executor, not a
certified safety controller.

## Verification

34 tests passed across discrete pure guards, mocked ROS submission, existing
response gate, collision-publication gate and local IK. Covered support offset
continuity, step/travel/lead/count bounds, nonresponse, worsening, invalid data,
freshness discontinuities, duplicate timestamps, quiet off-target feedback,
position/orientation wobble, collision rejection and stale reference rejection.
These are software tests only. No claim of successful real closed-loop motion
or valid pixel Jacobian until a staged hardware trial passes.

# Supported cancellation with an existing reference error

Status: review only; no goal or cancellation sent. This does not approve or
enable the legacy saved-plan executor. The operator has reported support;
this document does not certify its physical capacity.

## Why this is a different experiment

The original stage-A preflight rejects the current0.00495918 rad reference gap.
That rejection remains unchanged. Continuing requires explicit approval of a
supported reference-handoff experiment, not relabeling these data a pass of
the original zero-displacement preflight or relaxing tracking criteria.

The purpose is to observe the existing JTC's cancellation transition with a
known nonzero position-PD term, NOT to prove millimetre tracking. The command
is constant existing reference, not current actual and not an IK displacement.
It must not be described as guaranteed zero physical movement.

## Quantified handoff

From the last sample in logs/20261020_stage_a_isolated_readonly_03.json:

| Joint | Before position-PD Nm | Instant change on actual-reference reset Nm |
|---|---:|---:|
| J1 | 0 | 0 |
| J2 | -0.357061 | +0.357061 |
| J3 | 0 | 0 |
| J4 | -0.068666 | +0.068666 |
| J5 | +0.005341 | -0.005341 |
| J6 | +0.005341 | -0.005341 |
| J7 | 0 | 0 |

J2 applied gravity=+0.645844 and retained integral=-1.0 Nm; its feedforward
is-0.354156 Nm. Position-PD plus feedforward would change from-0.711217 to
-0.354156 Nm if state, gravity, integral and damping were unchanged. J4's
corresponding sum changes from+0.597932 to+0.666598 Nm. These nominal terms
exclude damping and firmware behavior and do NOT predict net delivered torque,
support forces or motion. Different feedback timestamps can add sample skew.

## Bounded proposed sequence

1. Fresh feedback, fixed reference and existing quietness checks; no other
   connected trajectory clients/publishers or observed active goals. Recompute
   and review the above terms if actual/reference state has changed. Do not
   reset a reference or integral to manufacture a passing starting condition.
2. Send exactly one four-second constant seven-joint action equal to existing
   reference, with zero velocity. Record its UUID and full source timestamps,
   actual/reference, MIT outputs, gravity/integral and reported effort.
3. While that owned action is confirmed active, request cancellation once.
   Observe the owned UUID response and require terminal CANCELED within2s.
   A success/completion race is NOT stage-A success and must NOT trigger the
   stage-B replacement action. No cancel-all or automatic retry.
4. Observe at least10s after cancellation. Retain original limits: reference
   agrees with cancellation-time actual within0.001 rad; actual/reference
   feedback fresh within0.25s; joint drift <=0.0008 rad and modeled TCP drift
   <=0.35mm from a fixed post-handoff origin. Log the transition separately so
   a large cancellation transient cannot disappear by choosing a later origin.
5. Any timeout, rejection, unknown UUID, stale data, unexpected reference,
   excessive transition/drift or support anomaly fails the experiment. No
   further target, retry, controller switch, integral reset or motor disable.
   Independent support must carry load; fault handling itself is not proof of
   stopping. Software must report unresolved outcomes explicitly and preserve
   available traces. Loss of client/ROS/CAN has no proved autonomous stop.

## Boundaries and decision

The original preflight remains blocked and the new experiment is not run by
this review. Its implementation must not invoke resolve_exit's successful-goal
replacement branch, since that would silently advance to stage B. Existing
exit transport can supply the owned cancel and terminal check, but no reviewed
stage-A command/feedback wrapper is currently registered as an executable.

Before sending commands, that small wrapper needs offline fault tests and
approval of this explicitly nonzero-support-transition scope. No new bottom-
level controller, gains, limits, URDF, zeros, TCP or hand-eye changes are needed
for the proposed experiment. Passing it would validate only the supported
handoff under tested conditions, not unsupported holding or J4 tracking.

## Minimal entry implemented; physical experiment not executed

This supersedes the earlier statement that no stage-A wrapper exists. Added
`scripts/stage_a_supported_cancel.py`, with injected single-goal orchestration
in `src/alignment/supported_cancel.py`. The old executor and 2 mm probe remain
blocked. Default live mode is read-only, without creating a trajectory action
client. Offline replay creates no ROS entities and cannot certify ownership.
Explicit physical mode requires both `--execute-supported-cancel` and
`--support-confirmed`; it cannot be combined with replay. These flags are not
a physical interlock or independent verification of support.

The supported preflight remains separate from the unchanged original stage-A
review. It accepts only the reviewed reference (within1e-6 rad), actual posture
within0.0008 rad, unchanged observed kp/kd and retained integral, seven complete
compensation states, original quietness/freshness bounds, no other trajectory
clients/publishers and no observed active goal. It reports the original stage-A
failure, rather than turning the0.00496 rad gap into accurate arrival. A
different state/gain/integral requires a new review, not a threshold adjustment.

Physical-mode code sends one constant-reference four-second action, observes
for0.5s, cancels that owned goal once and requires CANCELED. Any success race
or abort fails without a replacement action. Actual feedback is checked from
a fixed pre-send anchor, with violations latched even if subsequent feedback
returns to nominal. A separate pre-cancel anchor is recorded. Transition and
ten-second post-cancel checks retain0.0008 rad/0.35mm drift limits; reference
agreement retains0.001 rad. No automatic retry, motor disable, controller
switch, integral clear/freeze or further stage is implemented.

Faults do not claim motion stopped. If acceptance/terminal state is unresolved,
the node logs/alerts and issues no second target; the finite constant goal may
remain running/held by JTC. Independent support is essential and SIGKILL/ROS
loss still has no proved automatic stop. The entry does not repair J4 tracking.

Verification:

- 133 tests passed in3.67s across supported-cancel, JTC exit, original preflight,
  probe/IK/response/servo contracts, discrete adapters and offline load checks.
- Includes one-send/one-cancel order, all injected operation failures, no
  replacement on completion race, changed posture/reference/gains/integral,
  replay ownership refusal and rejection of replay plus execution flags.
- Live read-only default entry recorded4003 events at
  `logs/20261020_supported_cancel_entry_readonly_01.jsonl`. Supported preflight
  eligible=true, original_stage_a_eligible=false, execution_authorized=false.
  No send_requested, owned_goal, cancel_reply or terminal events are present.
- Actual joint span0.000381476 rad, model TCP span norm0.000314586m, reference
  gap0.004959182 rad. Other action clients=[] at inspection.

Only feedback ingestion/preflight ran on ROS hardware. Goal sending,
cancellation, transition and post-cancel holding are still fake-tested/code-
reviewed, NOT physically validated. Do not call the entry or the robot safe
based on these tests. This batch did not run the physical execution flags.

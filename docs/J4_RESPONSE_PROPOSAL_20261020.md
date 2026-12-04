# One-joint response comparison: proposal, not authorization

Purpose: distinguish an accurately delivered J4 position command with weak
actual response from target-generation/encoding errors. This is a new bounded
diagnostic, not stage B/C approval or a continuation of the failed hold test.
No executable is added and no motion is sent by this proposal.

## Unresolved prerequisite

Attempt03 did not pass strict physical holding acceptance. Available feedback
cannot independently certify actual motion below0.35mm, and independent support
loads were not measured. That issue must be explicitly addressed before this
proposal can be approved/run. Do not change tolerances or reset references to
manufacture eligibility. Continued operator support alone is not a software
proof of a validated stop or millimetre tracking.

## Candidate only, for later review

- Far from table/cube/other obstacles, independently supported, fresh stable
  actual/reference and complete MIT/compensation feedback; no other command
  clients or active goals. Fresh collision/limit checks, not historical replay.
- One J4 target based on current ACTUAL J4 plus0.003rad (~0.172deg,7.86 position
  codes); other joint references retained unchanged. This is smaller than the
  historical~0.01126rad J4 command change, not a larger probe to hide failure.
  The value is a proposed diagnostic, not a validated safe amplitude.
- Explicit reference at0s, diagnostic target at2.5s, same target at4.5s. No
  repeated catch-up, full-arm IK, gripper, visual servo or automatic reverse.
  First-point0 behavior has interpolation-component evidence, not general
  physical support certification.
- Review nominal change kp4*(target4-reference4), gravity variation and existing
  retained integral before execution. Do not clear integral or increase gains,
  torque caps or slew. Existing0.012rad command-step bound is not enlarged.
- Record raw source/receive times, owned UUID, reference/actual and MIT q/dq/
  kp/kd/feedforward, applied gravity, integral and reported effort continuously.
  JTC success alone never constitutes passing.

## Required discriminating evidence

The reference and SDK command must reach the same reviewed absolute endpoint.
Actual signed response must be clearly distinguishable from one-code jitter:
proposed >=75% of the intended J4 delta, <=0.001rad residual for2s, and the
existing stability/physical-safety gates. No-motion response must fail even if
JTC succeeds. These proposed criteria require review, not live implementation.

If reference/MIT target are correct but response remains weak at15s, stop the
diagnostic without retries and classify the remaining path as motor receipt/
PD-load/friction/integral/mechanical tracking, limited to the evidenced J4
chain. Do not call saturation the root cause without synchronized evidence.

Any loss of feedback, unexpected other-joint/reference change, support anomaly,
limit/collision issue or unresolved goal status fails the comparison. A reviewed
abort/hold procedure is mandatory before sending: current JTC may itself abort
to measured hold, while client loss can retain a target. Do not depend on an
untested cancel/disable fallback. No automatic advance or forced integral unload.

The immediate decision is review only. This proposal does not solve the hold
prerequisite and must not be used as an implicit bypass or a runnable recipe.

# J1 Kp80 / Kp66 fixed-path comparison preparation

Kp66 mid-pose read-only comparison after the approved low-to-mid movement:
relative to the Kp80 X10 baseline, actual joint differences were approximately
[-1.399, 0, +0.459, 0, 0, -0.787, -1.005] degrees. Reference differences were
[1, 2, 1, 2, 2, 1, 1] encoder counts, consistent with repaired endpoint
delivery versus the older sender. Feedback states were enabled and short-window
spans were at most one count. The Kp66 approach has not yet reproduced the
Kp80 baseline's X20 forward/return history. A direct X10 run at this point
would be diagnostic only, not a matched-state causal Kp comparison. No X10
motion was sent during this comparison.

Sender update: `scripts/position_code_math.py` now preserves decoded integer
reference codes using interior representatives. The future sender explicitly
publishes its endpoint and checks observed CAN position codes within 0.3 s.
This confirms transmitted command codes, not actual arrival or safe stopping.
Twelve focused offline tests passed, including exhaustive reference-code
preservation; syntax compilation passed. No motion using this modification
has been sent and the live target remains unchanged. This repair does not
remove posture-dependent tracking error or authorize low-height servoing.

Status: offline preparation only. No motion, controller switch, build or
gain change was performed by this preparation.

## Return-to-low preflight rejection

After the approved X10 reverse, the low-return screen rejected its starting
reference: maximum difference from the archived mid reference was 0.00114443
rad (three 16-bit position ticks), exceeding the unchanged 0.001 rad guard.
Actual tracking error remained below 0.06 rad and feedback was stable.
No low-return command was sent.

Source inspection found that the sender exited its interpolation loop without
explicitly publishing the exact endpoint. The SDK also truncates floating
position values to integer CAN codes. Archived mid-start references show
one-to-several tick cumulative shifts; these two mechanisms can contribute,
but their individual contributions have not been isolated. The sender now
explicitly publishes the endpoint after checking live state and before
destroying its publisher. Syntax compilation passed; this change has not
been exercised on hardware and does not itself solve encode/decode truncation
or prove endpoint receipt. No corrective reference was published to the live
arm. Do not widen the starting-reference guard to pass this failed screen.

An exhaustive Python double-precision replay of the SDK truncation formula
found 13,156/65,536 decoded position values re-encode one count lower. This
establishes an arithmetic drift mechanism, not the exact contribution to each
recorded segment. Choosing a value inside the same integer-code bin instead
of its floating boundary preserves all 65,536 codes in that replay, including
clamped endpoints. Tests in `tests/test_position_codec_roundtrip.py` cover both
properties; seven focused tests passed. No such representative conversion was
installed in the live sender or SDK. A compiled-SDK byte comparison and
explicit intended-code/observed-code receipt checks remain necessary before
using this technique for future trajectories. It does not justify correcting
the currently held reference or relaxing the failed start guard.

Compiled-SDK verification is now complete for the DM4340_48V position codec
used in this test: `scripts/verify_position_roundtrip_offline.cpp` was linked
against the existing candidate's `install/openarm_can/lib/libopenarm_can.a`.
It instantiated only a motor descriptor and called packet encoding in memory;
no socket or hardware interface was opened. All 65,536 position codes were
tested: boundary representatives produced 13,156 one-count losses; interior
representatives produced zero mismatches. Bytes containing velocity, gains and
feedforward remained identical between the two representations. This confirms
the arithmetic mechanism in the compiled SDK without modifying it. It does
not prove command receipt or authorize correcting the presently held target.

## Verified artifacts

- Kp80: `generated/stage3_right_j1_kp80_20261029`.
- Kp66: `generated/stage3_vmax10_left_readonly_20261029`.
- Both installed hardware libraries match their staging manifest SHA-256.
- Full source-tree byte comparison differs only in
  `openarm_hardware/src/v10_simple_hardware.cpp`: the normal write path
  overrides right J1 to Kp80 in the candidate; the baseline uses DEFAULT_KP.
- SDK sources and gravity model hash are unchanged. No rebuild is needed.
- Running bringup profile with original gripper must be separately checked
  against the chosen overlay before a cold deployment; existence of a sealed
  workspace does not authorize its activation.

## Frozen measurement

Use the 11 joint waypoints in
`logs/fixed_air_x10_approved_screen_20261102_01.json`, with the same 8-second
time law and 10.2-second post-publication observation. Do not regenerate a
different path from a changed reference and call it the same experiment.
The current Kp80 result is in `docs/X10_KP80_BASELINE_20261102.md`.

That result starts after an X20 forward/return pair, not directly after a
low-to-mid approach. Reproduce the same final approach direction and reference
sequence before comparison, recording actual starting joints, settling times,
reference errors and elapsed hold time. Differences must remain visible in the
report; perfect equality is not assumed. If they prevent a meaningful
comparison, do not claim a causal gain improvement or automatically repeat.

## Handover and finite comparison

The arm is presently at the X10 endpoint under Kp80. Do not deactivate or
change gains there. First separately screen and approve the exact X10 reverse
to mid and then the known mid-to-low path using fresh actual/command states.
The old X20-return and mid-to-low screens cannot be reused directly from the
X10 endpoint. Only after a supported low-pose cold handover may the reviewed
Kp66 overlay be activated and its library, gains, motor states and hold behavior
verified. Keep original-gripper, payload, gravity and all other settings fixed.

After separately approved approach/preconditioning, perform at most one Kp66
X10 measurement, without an automatic return or second candidate. Compare all
seven joint RMSE/max/end errors, actual-feedback FK XYZ increments, off-axis Z,
response and post-publish drift against the Kp80 record. The model-FK Z terms
partly cancel: reduced J1 error alone is not an acceptance criterion. If the
result is worse or inconclusive, stop this candidate rather than raise gains.

Any return or rollback is a separately screened supported handover, not a
hot switch. The operator reported an emergency stop with safe braking; software
stopping publication still retains the last target and is not an emergency
stop. This document does not verify physical TCP geometry or clear the scene.

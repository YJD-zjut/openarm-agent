# CAN delivery repair: staged, not deployed

> Updated status: a staged validation driver is now running with stale-only
> feedback queries. Both stationary passive CAN audits passed. Earlier sections
> below describe intermediate states; see
> `logs/can_delivery_patch_20261019/DEPLOYMENT_RESULT.md` for current evidence.

## Implemented

SDK files under `/home/yjd/openarm_ws/src/openarm_can`:

- `include/openarm/canbus/bounded_send.hpp`: nonblocking send helper, at most
  three attempts. Retry only ENOBUFS/EAGAIN/EINTR. Check a 200 us elapsed budget
  before each retry; abort on short write or permanent failure. No user-space
  backlog, unlimited retry, or old-target replay.
- `include/openarm/canbus/can_socket.hpp`: per-socket counters and accessor.
- `src/openarm/canbus/can_socket.cpp`: route all frame-write APIs through the
  helper. Report cumulative sends, retryable failures, final failures and errno
  at most once per second when a current error occurs. Recovered ENOBUFS is
  still counted and reported. SDK call sites can still ignore boolean results,
  but errors are no longer completely silent at the socket layer.

The 200 us budget is a retry decision deadline, NOT a hard real-time guarantee:
Linux scheduling, sleeping and error logging can overrun it. Eight writes may
each consume this budget. Assess controller-loop timing during rollout. No
reliable-delivery claim is made from successful host `send` alone.

Original SDK files copied before editing to
`logs/can_delivery_patch_20261019/original/` preserving their absolute-path tree.
No gains, model, zero offsets, controller mode or active CAN settings changed.

## Offline verification

`tests/test_bounded_can_send.cpp`: seven cases passed: immediate success,
transient recovery with errno retention, exhausted retries, permanent error,
short write, scheduler overrun and repeated interruption. No CAN device opened.
Changed socket implementation also compiled with `-Wall -Wextra -Werror`.

Full SDK build staged separately:

```text
/tmp/openarm_can_delivery_build_20261019
/tmp/openarm_can_delivery_install_20261019
/tmp/openarm_can_delivery_logs_20261019
```

The active hardware binary was NOT rebuilt or replaced. Its SHA256 is
`3740644e18fee6b6be3eefd1c675b1cc09478dded4687280144016d25ea54aa2`.
Candidate header changes affect object layout: do not mix old dependent binaries
with new headers/library. Rebuild the hardware dependency against the candidate
SDK in an isolated staging area before deployment. Do not just source the SDK
overlay and launch an old hardware binary.

## Safe deployment and acceptance

1. Obtain fresh support confirmation for the current elevated arm posture.
2. Preserve logs and stop hardware cleanly before any interface/driver changes.
3. Inspect transmit queue and send errno evidence. Current qlen is 10. A modest
   bounded queue (for example 32) is a candidate, not yet a verified fix. Never
   take CAN down while the controller is supporting the robot; never choose a
   huge queue that can retain stale motion commands. Do not run the generic
   configure script blindly: it takes interfaces down and touches other ports.
4. Start the rebuilt, ABI-consistent stack in measured-position hold, with the
   existing gravity model and original integral helper. Do not deploy both CAN
   and integral changes simultaneously.
5. Run passive audits before motion. At a 100 Hz loop, require each arm command
   ID to have approximately equal counts (within 2% of joint 1 over ten seconds),
   zero final-send failures, no listener loss and no recurrent command gaps
   above 30 ms. These are provisional transport acceptance criteria, not proof
   of safe actuation or Cartesian accuracy.
6. Repeat unchanged-target holding and response tests in stages. If transport
   improves but joint-1 behavior persists, retain the separate integral/friction
   investigation. Do not enlarge torque or workspace limits to force a pass.

Current status: source fix and isolated SDK build only; physical delivery,
holding and Cartesian performance remain unverified. No new motion was issued.

## First supported deployment

After fresh user support confirmation and power cycle, stopped old driver
cleanly and built `openarm_hardware` against the staged SDK. Hardware helper
CTest passed. The new plugin was confirmed in `/proc/35660/maps` at
`/tmp/openarm_hardware_delivery_install_20261019/openarm_hardware/lib/libopenarm_hardware.so`.
Original holding/integral settings remained unchanged; no motion trajectory sent.

With qlen still 10, telemetry captured actual errno 105 (ENOBUFS) on both CAN
interfaces, including final failures after bounded retries. At roughly 9470
attempts, can0 had 2095 final failures; can1 had 2199 failures at 9478 attempts.
This confirms send-buffer failures, not merely an inferred observer imbalance.
It does not prove they explain every joint-1 tracking issue.

Stopped the candidate bringup cleanly (launch 35656, hardware 35660). Opened a
sudo terminal to change ONLY can0/can1 txqueuelen to 32, guarded against an active
hardware process. No interface-down or bitrate command is included. Password
entry and verification of resulting queue lengths are pending; do not claim
queue change or delivery repair is complete until verified and re-audited.

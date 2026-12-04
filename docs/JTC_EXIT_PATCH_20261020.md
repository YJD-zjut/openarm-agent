# Minimal exit review

No motion, cancellation, hold replacement, controller switch or runtime gain
change was sent during this patch. The driver started earlier remains active;
this patch does not stop or disable it.

## Changes

- Check support confirmation before any active-goal cancellation in the offline
  exit resolver and its matching plan. Without support, alert explicitly that
  the existing target may remain active. This is not a safe-stop guarantee.
- Reject a cancel response that lists other goal UUIDs but not the owned goal.
  Empty responses still require terminal-result inspection (completion race).
- Suspend the legacy saved-plan physical execution CLI before ROS initialization.
  Its old timeout cancellation and exception cleanup are not safe to deploy.
  Plan validation without execution remains available.

## Verification and limits

51 tests passed across test_jtc_probe_plan.py, test_jtc_exit_transport.py and
test_probe_contract.py. These are fake-transport/offline tests, not hardware
validation. They do not prove load support, autonomous stopping, or J4 tracking.
The exit adapter remains unregistered; it is not silently wired into the old
executor. SIGKILL/client loss still cannot guarantee cancellation or stopping.

The next hardware step must be a separately approved, supported cancellation
and hold experiment, with owned UUID/result evidence, fresh reference/actual
feedback and at least ten seconds of residual-drift recording. Do not run the
full observation return, 2 mm probe or visual servo as a substitute for that
test. No integrator reset, motor disable or gain/cap change is authorized here.

## Completed offline follow-up

The exit transport now requires both `actual_source_stamp_sec` and
`reference_source_stamp_sec` in its injected snapshot, in addition to source
and receipt ages. Hold dwell uses the actual feedback timestamp, never the
caller's current ROS time. Repeated actual or controller samples lasting over
0.25 seconds fail even if the caller incorrectly reports zero ages. Backward
source clocks, invalid stamps and invalid operation deadlines also fail.
Snapshot producers must preserve the original message stamps; no current-time
substitution is allowed. No live producer is connected by this patch.

Expanded regression: 104 passed in 2.42 s across the exit transport, probe plan,
probe contract, IK, response gate, discrete adapters, servo gate and offline
load-screen tests. Cases include stale/repeated samples, backward source time,
foreign cancel UUID, missing support and residual joint drift. This includes
the historical absolute-IK endpoint checks; the original 0.012 rad bound stays
unchanged, so the recorded excessive reference-to-IK step is still rejected.

CLI checks against the newly generated 31-point observation-return plan:
validation without `--execute` exits 0; `--execute` exits 2 at the explicit
suspension guard before ROS initialization. Neither check creates an action
client or sends movement. The source classes remain importable for offline
testing, so this CLI guard is not a hardware interlock against other programs.

Offline exit corrections are complete for this scope. Physical load-support
handoff and tracking remain unverified; do not call the overall robot repaired.
In particular, these tests cannot explain away or fix J4's historical 0.645 deg
command versus 0.022 deg response. Any live adapter connection must follow a
separate review and an explicitly approved supported experiment, not silently
enable this legacy executor.

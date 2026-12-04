# Isolated Gravity-Only Candidate Build

## Status

Built, offline tested and sealed. Not loaded into the robot driver and no
hardware command was sent by this work. Existing driver PID9043 retains its
existing target and baseline library. Do not power-cycle the raised arm or
hot-switch libraries based only on successful compilation.

Workspace: `generated/stage3_gravity_only_20261027/`.
Manifest: `staging/manifest.json`.
Build summary: `BUILD_VERIFICATION.json`.

## Deliberately Limited Change

Copied the currently deployed isolated Stage3 source tree. Only four existing
files changed: hardware CMakeLists.txt, package.xml, hardware header and hardware
implementation. Added one gravity helper and its C++ test. SDK source, motor
types/encoding, gain vectors, position command interfaces, gripper logic and
trajectory sender were not changed. Neither physical URDF nor inertia, zero,
TCP or hand-eye parameters were edited.

The helper ports the existing KDL chain gravity calculation and bounded
shaping, not the full main-workspace controller. It uses measured joint
positions and gravity [0,0,-9.81], current stock model, existing default0.75
scale,2second ramp, limits[6,6,3.5,3.5,2,1.5,1.5], and0.04 per-write slew.
No integral, friction compensation, dynamic unloading, impedance overlay or
Cartesian correction multiplier was introduced. These are candidate values,
not validated real-hardware settings.

The candidate validates model/chain order and finite parameters before CAN
construction, rather than silently falling back if enabled model loading
fails. Enabled gravity is restricted to the right arm with startup-zero off.
It exports applied gravity state per right-arm joint. The gravity ramp resets
at each activation and remains inactive before activation. This is a small
explicit deviation from the older initialization-timestamp ramp, preventing
configuration delay from consuming the ramp before enable.

On an invalid gravity update, the preceding bounded feedforward is retained
and an error logged; it is not zeroed or replaced with a disable command.
That behavior is not a validated full fault-stop or fresh-feedback guarantee.
The baseline hardware feedback/stop limitations remain; no new watchdog or
controller architecture was added. Existing deactivation still disables
motors. No claim of safe unassisted raised-pose process termination is made.

## Verification

- Three packages built: openarm_can, openarm_hardware, openarm_bringup.
- One CTest passed, including739 checks (many are repeated ramp/slew updates,
  not739 independent scenarios). Covers unavailable model, invalid prefix/
  parameters, no initialized solver, exact seven-joint gravity fixture,
  ramp start, slew, clipping, reset, zero scale and nonfinite-input retention.
-45 Python tests passed, including six new artifact checks. They verify source
  hashes, unchanged SDK, exact A/B config difference, unconfigured hardware,
  gripper/startup settings, geometry preservation, absent integral and own SDK
  static linkage. No hardware instance is initialized by these tests.
- An early gravity fixture comparison incorrectly used a nearby log-window
  mean as its reference. It was corrected to the exact test joint vector;
  numerical tolerance was not loosened. Final tests pass.
- Library dependencies resolve; the CAN SDK is statically linked from this
  workspace, not another overlay. Current driver maps still show the baseline
  library, not this candidate.
- The build retained an existing unused-current_joint compiler warning in
  gripper code. No unrelated gripper cleanup was made.

## Configurations and Next Boundary

`staging/baseline_off_unconfigured.yaml` and
`staging/gravity_on_unconfigured.yaml` differ only by the right-arm gravity
enable flag. Both leave both hardware components unconfigured, hand=false
and return_to_zero_on_activate=false. The left gravity flag is always false.
No auto-start launcher or motion command was run. Use these only after a
separately reviewed cold low-pose handover and explicit test approval.

This build does not establish gravity model accuracy, bracket load, real
feedback freshness, stationary support or improved tracking. The first
physical step remains low-pose initialization/hold only, not automatic
observation restoration, X testing, visual servoing or grasping.

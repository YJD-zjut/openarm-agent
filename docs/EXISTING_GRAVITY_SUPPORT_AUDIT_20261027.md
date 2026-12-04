# Existing Gravity Support Audit

## Scope

Read-only source/config/log analysis and offline KDL calculation. No CAN
query, enable/disable, controller switch, runtime parameter change or motion
was performed. No existing URDF, inertia, zero, TCP, gain or torque limit was
edited. The currently active Stage3 library was not replaced.

## Existing Implementations

| Implementation | Available behavior | Suitability for isolated comparison |
| --- | --- | --- |
| Deployed isolated Stage3 candidate | MIT PD, existing position sender, no host model gravity/integral | Current baseline |
| Main workspace ROS2 hardware plugin | KDL gravity feedforward, position-integral flag, effort overlays and modified switch handling | Gravity exists, but whole plugin is not a one-variable comparison |
| Standalone gravity_comp | KDL gravity plus adaptive hold targets/gains, velocity damping, payload-hold and soft-release modes | Manual teaching tool, not a substitute for the current trajectory executor |

Source paths reviewed:

- `/home/yjd/openarm_ws/src/openarm_ros2/openarm_hardware/src/v10_simple_hardware.cpp`
- Its sibling `include/openarm_hardware/v10_simple_hardware.hpp` and CMakeLists.txt.
- `/home/yjd/openarm_ws/src/openarm_teleop/src/controller/dynamics.cpp`
- `/home/yjd/openarm_ws/src/openarm_teleop/control/gravity_compasation.cpp`
- `scripts/start_visual_grasp_bringup.sh`
- `scripts/launch_stock_gripper_grav_comp.sh`
- `config/right_wrist_payload_candidate.yaml`

The main hardware plugin has separate flags for gravity and integral. Its
current arm Kp is [72,72,62,60,14,14,14], unlike the deployed
[66,66,60.5,52.8,13.2,14.52,13.2]. It also has effort-overlay and mode-switch
behavior. Merely setting integral=false and starting that plugin would change
more than gravity support. The existing visual-grasp launcher explicitly
enables integral and selects the estimated D435 payload model: do not run it
as the proposed gravity-only comparison.

## Existing Gravity Path

The reused Dynamics class extracts the chain from openarm_body_link0 to
openarm_right_hand, with KDL gravity vector [0,0,-9.81], and evaluates it at
actual joint positions. The ROS2 implementation scales gravity, ramps it,
clamps per joint and slew-limits before adding it to MIT feedforward.
Existing default scale is0.75, ramp2seconds, with limits
[6,6,3.5,3.5,2,1.5,1.5] and per-write increment0.04. These are source facts,
not validated new settings or permission to raise/modify limits.

The ramp timestamp is set at initialization rather than visibly reset in
on_activate. Activation enables motors and syncs target to actual; mode
switches also sync to actual and reset integral. Deactivation disables motors.
Consequently starting/switching this implementation while the raised arm is
supported by its old PD error is not a continuous support handover.
The gravity initializer also continues without feedforward if model loading
fails; an eventual gravity-only comparison must verify successful model
initialization before enabling rather than silently treat fallback as valid.

## Offline Model Check

Only the existing make_gravity_chain function was called, not HardwareRig or
any hardware constructor. Existing stock models both give the same right-arm
gravity predictions. No model regeneration or inertia edits were made.

| Joint | Baseline model gravity | Final model gravity | Baseline reported effort | Final reported effort |
| --- | ---: | ---: | ---: | ---: |
| J2 | +2.131 | +2.115 | +3.201 | +1.517 |
| J4 | +2.034 | +1.991 | +3.139 | +1.401 |
| J6 | +0.00208 | +0.00231 | +0.349 | +0.349 |

Model values are nominal Nm; telemetry values use the SDK effort convention.
Their physical equivalence and model accuracy have not been independently
verified. The small predicted gravity change versus large effort change
means missing gravity feedforward alone is not established as the full cause.
Friction/hysteresis, model/load error and drive behavior remain relevant.
The wrist mismatch is particularly important: stock-model gravity alone is
not evidence of a solution for the observed J6 absolute offset.

The removed-camera D435 candidate still includes an estimated0.120kg payload
and unverified center [0.100,0,-0.020]m. It predicts different wrist and proximal
torques and must not be used automatically now. The operator confirmed camera
removal, not bracket removal; stock-model predictions omit any retained mount.

Preserved numerical evidence and original model hashes:
`logs/gravity_support_audit_20261027.json`.

## Minimal Candidate and Finite Comparison Proposal

No candidate has been built or deployed in this audit. If approved, preserve
the current baseline and make one independent copy of the deployed Stage3
candidate. Reuse only the existing Dynamics/KDL gravity calculation and its
bounded feedforward shaping. Keep SDK, CAN encoding, all Kp/Kd, position
interface, trajectory sender, controller config, zeros and geometry identical.
Keep integral, dynamic unloading, impedance overlays and extra compensation
absent. No online tuning or new controller is proposed.

Before any physical test, build and inspect that isolated artifact and test
gravity-off equivalence, model/chain initialization failure, seven-joint
ordering, finite values, existing clamping/ramp behavior and unchanged sender.
Re-evaluate baseline and proposed support with current feedback offline. Do
not feed the new gravity term on top of the old raised-pose reference: it
would add support already provided by the position error and may move the arm.

Physical comparison, only after separate approval:

1. Use the already agreed low-pose/power-off handover, not a live controller
   replacement. Establish the current unloaded geometry/payload condition.
2. Activate the isolated candidate at measured low pose and first check hold,
   actual/reference motion, freshness and applied gravity. No automatic next
   stage if holding is abnormal; do not simply disable a raised arm.
3. After reviewing that result, approach only the previously checked safe
   observation route. Compare actual/reference error and stability, not just
   sender completion. Stop progression on drift or tracking-envelope failure.
4. Only if the preceding checks pass, perform one reviewed X+10mm segment.
   Report direction, measured displacement/cross-axis motion and post-exit
   stability. Do not silently change gains/limits to obtain a pass.

If the existing gravity path does not materially improve task response, end
that comparison and focus on measured friction/drive behavior with its concrete
evidence. Do not add integral or reciprocal motion scaling as an automatic
next step. This plan does not authorize motion or establish controller safety.

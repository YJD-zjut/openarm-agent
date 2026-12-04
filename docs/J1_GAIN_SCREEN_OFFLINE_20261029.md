# J1 Single-Variable Gain Screen

Offline arithmetic only. No gain source edit, build, parameter deployment,
controller transition, motor query or motion. This is a diagnostic proposal,
not approval for a physical experiment or identification of a faulty joint.

Paired captures report transmitted J1 Kp65.9341 (nominal66), Kd2.79976,
and position-error range0.98356..2.31684degrees. With identical actual/reference
positions, velocity and feedforward, changing only transmitted Kp changes
the instantaneous proportional term by `(Kp_new-Kp_old)*error_rad`.
SDK encoding uses a truncated12bit field across0..500.

| Nominal Kp | Encoded Kp | Additional instantaneous P, SDK units |
| --- | ---: | --- |
| 70 | 69.9634 | 0.0692..0.1629 |
| 80 | 79.9756 | 0.2410..0.5678 |
| 100 | 100 | 0.5848..1.3775 |

For a hypothetical fixed residual torque, inverse-stiffness scaling would give
error ratios0.9424/0.8244/0.6593. These are not predictions for the real robot:
friction, gravity, coupling, transient damping and internal drive behavior can
change. No certified output-shaft torque, current reserve, thermal envelope or
stability guarantee follows from this calculation or the TMAX54 encoding range.

## Bounded Candidate

Kp80, J1 only, is a candidate for further offline review because70 yields a
small arithmetic difference and100 gives a substantially larger change.
Neither choice is a proven effective or safe setting. Keep Kd, all other
joint gains, gravity shaping, SDK profile, payload, initial-reference semantics
and path unchanged. J1 is selected by the present position sensitivity and
paired response, not assumed to be the sole source of error.

Do not hot-change Kp at the raised pose: existing reference error would change
support immediately. Any physical test requires separate operator approval,
reviewed cold low-pose handover, current-load confirmation and checking the
existing tracking/stop limits. Do not interpret public example gain values as
validation. No automatic gain sweep or extra compensation is proposed.

If eventually tested, use one matched air-path comparison, report actual X/Y/Z,
response delay, all-joint errors, post-publisher movement and stability. Stop
the comparison on worsened response, oscillation or violated guards; do not
escalate gains automatically. Lack of improvement ends this candidate rather
than proving a motor fault or authorizing more tuning.

## Offline Build Completed

Candidate workspace: `generated/stage3_right_j1_kp80_20261029`. Only the
normal write path selects80 for right J1; the shared default array, left arm,
other joints, Kd, FF shaping, SDK and model remain unchanged. The activation
zero-return branch is unchanged and must remain disabled as in the baseline
configuration. This candidate is not intended for any other startup profile.

Three packages built, two source/linkage regression tests passed, and the
existing gravity CTest1/1 passed. These are not lifecycle/physical stability
tests. An existing unused-variable warning remains. Candidate hardware library
SHA256: `6b8f841cfa599c62aeee16d4f6bd1582010d7cd1281bfd877e4a243b7f77c417`.
No launcher was changed to accept or activate it. Runtime PID9279 still maps
the baseline left-readonly/VMAX10 library, not the Kp80 candidate. No motion,
shutdown or live gain change was sent during this build.

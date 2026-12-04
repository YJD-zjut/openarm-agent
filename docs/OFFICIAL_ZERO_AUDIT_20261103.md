# Official zero calibration audit

## New supervised executable entry

The measurement-only executable is now
`scripts/run_official_zero_measurement.sh`; see
`docs/OFFICIAL_ZERO_MEASUREMENT_RUNBOOK_20261103.md`. This supersedes earlier
notes that no real SDK binding/launcher exists. The old candidate top-level
still intentionally refuses execution; the new entry supplies the guarded
startup, actual SDK fields, kernel-timestamp feedback, per-stage operator
checkpoints, continuous retained support and explicit supported disable.
Twenty-eight focused tests passed. Real CAN timestamp queries returned all
eight disabled motors without enable or trajectory frames. No new entry was
run with motor enable; runnable does not mean mechanically commissioned.
Persistent writing remains unavailable by design.

## Measurement sequence integration

`src/calibration/measured_homing_session.py` now binds the isolated sequence's
movement/search calls to explicit per-joint bounds, all-eight-motor freshness
checks, operator checkpoints and retained complete-command support. Component
proxies route actual outgoing updates through the support cache, including
gripper identity translation. Normal completion and faults freeze the retained
vector; original sequence functions are restored, automatic restart is refused,
and no motor enable, disable or zero write API exists in the session.
Twenty-five focused tests pass, including full seven-joint/gripper mock flow
and a mid-sequence receive fault. This is an integration test with injected
transports, not real SDK or mechanical-limit validation. A real launcher,
MITParam field binding, reviewed per-joint physical bounds and support handling
after session exit have not been commissioned. Hardware entry remains disabled;
do not present this module as a ready-to-run whole-arm calibration command.

## Full-sequence symbolic verification

An SDK-free ideal-stop replay of the isolated right-arm v1 sequence finishes
at [0,-90,0,0,0,0,0] degrees in its declared stop-reference coordinates.
Crucially, the current URDF's right J2 limits are [-10,190], whereas the
script declares [-100,100]: they differ by exactly +90 degrees. A consistent
coordinate transformation would therefore map that final J2=-90 to model zero.
This is strong evidence of a reference-convention difference, not proof of a
faulty final J2 pose. It does not independently establish the physical limits
or authorize a zero write. Earlier concern about the TODO must be read with
this result: the actual relative sequence can implement home without invoking
the unused computed absolute-goal function. Twenty-three focused tests pass,
including the full symbolic sequence and exact J2 interval transformation.
The full hardware adapter remains unbound; no calibration was executed.

## Retained-support repair and offline completion boundary

`src/calibration/retained_homing_support.py` implements transport-injected
retention of seven complete MIT vectors plus the gripper command. A hold
preserves position, Kp, Kd, velocity and feedforward exactly; it does not
reset to actual feedback or select different holding gains. Motion freezes
after a hold request, transport exceptions propagate, and even successful
transmission explicitly reports `physical_stop_verified=False`. Tests cover
unchanged seven-axis support, single-joint isolation, invalid inputs and
transport failure. Twenty-one focused tests pass across the support, feedback
and candidate modules. No live hardware interface or shared homing code changed.

This completes the isolated support component, NOT the whole-arm executable.
The official motion sequence still does not pass the guards and support adapter
through all its calls; its top-level hardware entry remains disabled. The new
support component is transport-injected and has not been bound to the real SDK
or validated under real load. Claiming fully repaired, deployable calibration
would be incorrect. No motor enable, calibration motion or persistent write
was performed during this work.

## Existing support adapter review

Read-only inspection of `src/calibration/homing_hardware.py` found that
`fault_hold()` invokes `hold_last()`, which clears the active joint and resets
all targets to `last_state.position`. `_write_commands()` then uses holding
gains rather than the former active search/move gains. This changes both
position-error support and gain terms; it is not preservation of the last
complete MIT command vector. Its feedback age is also based on userspace
dequeue time rather than kernel receive time. Consequently this adapter is
not approved as a drop-in support callback for the new isolated candidate.
No shared adapter or running hardware was changed. A future fault handler
must explicitly distinguish retaining the last reviewed command from actual
motion arrest; neither resetting reference nor retaining a target alone proves
an immediate stop. With communication loss, a resend may itself fail, so
operator braking/support remains a separate physical safeguard, not a software
success condition.

## Isolated candidate repair status

Further offline additions: interpolation refuses unbound freshness/travel/
support guards and checks freshness before commands and after receive. Search
requires explicit travel/torque bounds and an abort-hold callback, checks
timeout, commanded and actual travel, and torque before each command. Contact
requires movement, signed effort, low velocity and persistence; command lead
is frozen during contact confirmation. Fourteen focused feedback/candidate
tests pass, including travel/torque faults requesting hold before further I/O.
These callbacks are not wired into the full sequence. Communication exceptions,
interpolation deadlines, all-axis guarding and verified support behavior still
require completion; the existing finally-disable path is not accepted as safe
support. Hardware entry remains unconditionally disabled. No calibration ran.

`generated/official_zero_review_20261103/zero_measurement_candidate.py`
now assigns GRIPPER a distinct identity 7 and maps it to index 0 only when
accessing its separate component. J1 remains identity/index 0. Offline tests
verify that v1 J1 limits remain [-80,200] degrees and gripper limits remain
[-60,0], and all eight component-index mappings are correct. Search freshness
checks use the distinct joint identity before command and again after receive.
Six focused offline tests pass. The SDK and live robot were not changed.

The candidate still refuses all hardware entry. Real per-motor timestamp
binding, interpolation-wide checks, bounded joint travel, contact persistence,
and validated abnormal-stop/support behavior remain unresolved; a boolean
callback parameter alone is not an implemented safety mechanism. Existing
`src/calibration/homing_hardware.py` also still selects/decodes J3/J4 as
DM4340/VMAX8, so it must not be reused unchanged for the current VMAX10 chain.

## Executable offline verification

AST-isolated execution of only JointID and MECH_LIM_V1 (no SDK import) confirmed
J1 is GRIPPER, J1's dictionary limits resolve to [-60,0] rather than [-80,200],
and the final gripper-equality skip also skips J1. AST call inspection confirms
no call to move_to_precise_home and one set_zero_all call. Important nuance:
the right-arm sequence DOES perform relative return moves before final writing;
the TODO alone does not prove the robot remains at every stop or never returns
home. Its right-arm ideal dictionary also separately assigns J1=-80 degrees.
Do not infer a wrong right-arm final pose solely from the overwritten generic
limit dictionary without tracing every use.

The limit-search loop is unbounded (while True) and checks only velocity and
feedback effort, with no search deadline or feedback-age check. Motor setup
selects DM4340 for J3/J4, requiring compatibility review against our VMAX10
profile. These unresolved conditions prevent direct hardware execution.
No motor enable, motion, persistent zero write or parameter change occurred.

Read-only audit; no calibration, motor enable, or zero write performed.
Official repository cloned in isolation to `/tmp/openarm_can_zero_audit_20261103`.
Commit: `f3ca25bbda1e239f4cc81f4563fbc75538fef874`.
File: `setup/openarm-can-zero-position-calibration`.

The current official motor-configuration documentation explicitly supports
`--robot-version v1`; the default is v2. This corrects the assumption that
official whole-arm calibration is limited to v2.

The inspected current script and the vendor-delivered Python reference both
define J1=0 and GRIPPER=0 in an IntEnum. Those are aliases; using them as keys
in the same mechanical-limit dictionary overwrites J1's entry with the gripper
entry. Equality checks against GRIPPER also match J1. This is a concrete
source-level conflict, not merely a model-versus-hardware convention question.

Both versions compute an absolute arm home goal, leave
`move_to_precise_home(openarm, arm_goal_abs)` as a TODO, and then disable all
motors and call `set_zero_all()`. The computed goal is not executed there.
This does not by itself establish every final physical pose in the preceding
sequence, but the computed home goal cannot be treated as verified arrival.

The official script also uses startup gains [300,300,150,150,40,40,30], which
must not be confused with the current Stage 3 holding configuration. Do not
run or import the script into the active control environment as an execution
shortcut. Preserve the downloaded revision and compare motor identity,
reference geometry, sequence end states and persistent-write targets before
proposing a bounded, supervised measurement-only adaptation. Do not enable
previously disabled homing profiles merely because a v1 switch exists.

Sources:
- https://docs.openarm.dev/setup/openarm-setup/motor-config/
- https://github.com/enactic/openarm_can/blob/f3ca25bbda1e239f4cc81f4563fbc75538fef874/setup/openarm-can-zero-position-calibration

# Offline restore-load screening

Hardware remains stopped. No robot/ROS/CAN startup, torque/gain/cap change,
calibration change or executable trajectory was produced. Original references
and raw logs preserved. Tools: `scripts/analyze_restore_load_offline.py`, tests
`tests/test_restore_load_offline.py`. Raw reports: logs/20261020_restore_load_screen_01..03.json.

## Inputs and boundaries

Historical pre-side-lift actual start, not today's unknown resting joint state;
recorded actual observation reference; same D435 payload gravity URDF and KDL
chain as existing model. Sample joint-segment interpolation every <=.01 rad.
Screen against existing gravity feedforward caps [8,6,3.5,3.5,2,1.5,1.5] Nm.
These caps are NOT total motor torque capacity; gravity-only screening is a
conservative comparison, not proof of control feasibility or physical safety.
Collision checking, acceleration/dynamic torque and true kinematic accuracy are
not established by this tool. Candidate waypoints deliberately lack executor
`points` format and explicitly carry execution_authorized=false.

## Results

Old planned side-lift/restore route model maximum gravity demand:
[5.575,11.756,3.687,4.406,.330,.879,.620] Nm. Large lateral lift dominates J2.
Holding other joints and raising shoulder to1.5 rad must not be repeated.

16 fold-first/lateral combinations were screened, then64 combinations including
low-shoulder axial rotation. Fold-first can lower J2 but creates J4 peaks up to
~4.55 Nm in the best normalized-load fold candidate. No cap was increased.

The original fixed observation joint solution has J3 demand3.620 Nm, slightly
above3.5 Nm. Any route ending exactly at those joints necessarily fails this
particular gravity-only screen, regardless of transit improvement. This does
not prove the pose is physically unreachable (motor PD/integral also support
load), but it leaves little evidence for stable millimetre control.

An optional redundant IK search kept the SAME modeled TCP within .1045 mm and
.0304 deg. Original reference was not edited. The alternative joint solution
still has J3 demand3.50875 Nm and approaches the existing J6 joint-margin bound;
it is not an accepted replacement. Candidate-found means pose residual passed,
not all load/collision criteria passed.

Coordinated straight joint interpolation to this alternative, included only as
an OFFLINE comparison, has gravity peaks:
[5.504,2.255,3.509,2.822,.174,.228,.203] Nm. It greatly reduces J2/J4 load relative
to the old side swing but still fails the J3 screen. It has NOT been checked
against the table or self-collision and must not be executed.

## Decision

Discard the old high-load side-swing route. Favor coordinated folding/lifting
as the next model-planning direction, not a single shoulder joint sweep. The
current bounded search did NOT find a fully accepted route; do not claim one
exists or relax3.5 Nm to label3.509 a pass. A future collision-aware plan must
also review observation-pose load margin, without changing URDF, zeros, TCP,
hand-eye or torque caps. No autonomous motion is enabled by this work.

Before any real plan execution: fresh actual full-robot start state, verified
table/obstacles, model collision checks at dense joint steps and supported
entry/exit review remain required. Do not replay these historical candidates.

Verification: 96 Python tests passed in2.26 s, including dense step/endpoints,
nonfinite input rejection, J2 overload and endpoint overload rejection. Tests
do not validate a physical plant, payload mass accuracy or safe cancellation.

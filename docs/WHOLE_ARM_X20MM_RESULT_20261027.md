# Whole-Arm X+20mm Diagnostic Result

## Scope

User continued whole-arm acceptance after observation restoration. No external
measurement method or physical orientation record was supplied. The assistant
explicitly labeled the continuation feedback/model diagnosis, not passed
physical metrology. No physical acceptance is inferred from this test.

Current driver33316 remained the unchanged J6Kp20 candidate. Fresh five-second
passive stability, states and reference continuity passed. Goal was actual
TCP +[20,0,0]mm with actual starting orientation, continuously generated from
retained reference without resetting support.1056 model checks, unchanged
gravity caps and spatial increment bounds passed. Eight-second quintic peak
joint speed0.02975rad/s. Command orientation transitioned1.896deg from the
offset reference to the actual-orientation goal; no absolute attitude jump.

Evidence: `logs/whole_arm_x20mm_kp20_20261027_1800/`, containing preflight,
plan, raw CAN, execution, `analysis.json`, `mit_analysis.json` and offline
`fk_sensitivity.json`.

## Results

| Metric | Result |
| --- | --- |
| Desired actual displacement | [20,0,0]mm |
| Encoded target relative to baseline actual | [19.875,0.073,-0.157]mm |
| Actual encoder/FK displacement | [10.613,-0.627,-8.276]mm |
| Actual minus frozen desired goal | [-9.300,-0.627,-8.207]mm |
| Position error to frozen desired goal | 12.419mm |
| Actual orientation change | 1.672deg |
| First X change above0.5mm during ramp | 3.275sec |
| Post-publisher10second XYZ spans | [0.045,0.188,0.005]mm |
| Post-publisher mean drift | [0,0,0]mm at saved phase-mean resolution |

Sender completed without guard fault. Per-joint post-publisher spans were at
most one tick0.02186deg. No downward task displacement was requested, yet
software FK Z fell8.28mm. Stable holding is not accurate execution. This did
not satisfy the intended pure-horizontal motion goal and does not establish
local Cartesian readiness. External physical accuracy remains unmeasured.
This is not a matched-state causal comparison against the older Kp14.52 trial.

## Prioritize the Error With Geometry Evidence

| Joint | Target relative to initial actual deg | Actual change deg | Final target-minus-actual deg |
| --- | --- | --- | --- |
| J1 | 2.824 | 0.486 | 2.339 |
| J2 | -3.300 | -2.929 | -0.372 |
| J3 | -0.306 | 0.000 | -0.306 |
| J4 | -5.989 | -5.464 | -0.525 |
| J5 | 0.962 | 0.285 | 0.677 |
| J6 | 2.978 | 1.732 | 1.246 |
| J7 | -0.372 | 0.000 | -0.372 |

J1 endpoint decoded P approximately2.691 plus FF4.286 SDK units, reported
effort6.924. J6 P approximately0.433, FF-0.0122 and reported effort0.408.
Reported effort is not independent output-shaft torque. Neither a mechanical
root cause nor internal current headroom is established by these values.

The encoded-target FK error was[-9.262,-0.701,-8.118]mm (norm approximately
12.34mm). Offline substituting only J1's command angle for its actual angle,
with all other actual angles fixed, changes position by[11.594,-0.00004,10.182]mm
and leaves error[2.332,-0.701,2.064]mm, norm3.192mm. The corresponding J6-only
substitution changes position by approximately[-0.710,0.028,0.004]mm.

This is sensitivity analysis, not a motor command, coupled response prediction
or proof that adjusting J1 alone will physically fix the whole arm. Individual
substitutions are nonlinear and must not be added as independent contributions.
Nevertheless it provides a concrete reason to prioritize J1 rather than keep
treating J6's angle error as the main Cartesian-position bottleneck here.
Earlier wrist-focused tests did not resolve the dominant error in this pose.

## Finite Boundary

No reverse, return, task descent, closure, automatic gain escalation or visual
servo followed. The current reference is this test's endpoint, not the original
observation pose. Model-only MoveIt was stopped. Current driver33316 continues
holding the final bounded reference.

Do not repeat the same full-arm test unchanged. Any next repair should be
limited to J1's executed response and its large load-support/static-error
relationship, using existing wire/feedback evidence first, rather than more
J6 tuning, hand-eye/URDF changes or upper-level offsets. Any physical J1 test
or gain change requires its own bounded plan and approval. Whole-arm/physical
acceptance remains open; no grasp or ACT collection is authorized by this run.

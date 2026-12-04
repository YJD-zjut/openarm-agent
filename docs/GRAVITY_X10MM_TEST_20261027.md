# Gravity Candidate X+10mm Test

## Scope and Preparation

Operator approved one X+10mm air test from the candidate observation hold.
SDK, gains, scale0.75, ramp, torque limits, model, trajectory sender and existing
motion/stability guards were unchanged. No integral, descent, gripper command,
reverse or automatic return. Right driver12830 retains the final target.

The preparation tool gained an explicit gravity-candidate mode using the
current candidate/driver and its observation feedback record, not the older
pure-PD feedback. A five-second passive baseline passed the same limits.
It reused the identical six IK waypoints and retained command start. Position
feedback was not reset into the command or used as an integration origin.
The current helper's plan current_feedback_reference string is "None" because
no external-reference argument was supplied; the actual checked gravity-mode
reference is the preceding gravity observation execution, recorded in analysis.

An offline-only preparation initially failed because a temporary KDL chain was
not retained for the solver lifetime. This was fixed by keeping a chain object;
no motor command or partial motion occurred during that failure. Subsequent
model calculation passed without changing limits. The runtime script checked
model collision/limits and a five-second FK stationary baseline before sending.
Left-arm collision state used the current-session disabled snapshot rather
than continuously live left feedback. Real model/camera/bracket accuracy is
not independently established by these checks.

## Results

Evidence: `logs/gravity_x10mm_20261027/` contains preflight, plan, raw CAN,
sampled result, numeric analysis and paired MIT analysis.

| Metric | Gravity candidate | Earlier same-day pure PD |
| --- | ---: | ---: |
| Actual X displacement | +4.344mm | +3.949mm |
| Actual Y displacement | +0.143mm | -1.776mm |
| Actual Z displacement | +3.660mm | +0.972mm |
| Actual orientation change | 1.159deg | 0.769deg |
| First observed X response >0.5mm during ramp | 4.635sec | 4.923sec |

Encoded command FK displacement is[+9.914,-0.080,-0.140]mm for both. Displacement
uses baseline and final two-second hold means, with encoder plus software FK,
not independent physical measurement. The15.748second movement is a segmented
ramp, so onset is not a full-step latency. Initial arm states and queue settings
differ; single runs do not establish repeatable improvement or degradation.

| Joint | Command increment (deg) | Actual increment (deg) |
| --- | ---: | ---: |
| J1 | +1.246 | +1.137 |
| J2 | -1.683 | -0.206 |
| J3 | +0.066 | approximately0 |
| J4 | -2.929 | -0.459 |
| J5 | +0.546 | +0.614 |
| J6 | +1.508 | +1.489 |
| J7 | -0.372 | -0.237 |

J2/J4 still have poor incremental response despite improved static observation
arrival. Their final position errors are now negative (approximately-0.210deg
and-0.699deg), but reported total effort is still positive (approximately1.252
and0.712 SDK units) due to gravity feedforward. Neither positive nor negative
position error alone proves the sign of total actuator drive. Effort broadly
matches the transmitted PD plus feedforward calculation; it is not independent
shaft torque or proof of available current headroom. Internal motor limiting,
friction and model error remain unresolved.

The ten-second post-publisher phase is included in the original raw capture.
FK coordinate spans were[0.020,0.203,0.007]mm; endpoint mean drift was
approximately[-0.001,-0.007,+0.000]mm. This supports no discernible sustained
drift in that window, not unlimited hold reliability.49 focused Python tests
passed; these do not validate physical motion accuracy.

## Decision

Do not accept reliable local Cartesian execution or restore visual servoing,
automatic descent or ACT execution from this result. Gravity improved coarse
static observation tracking but has not demonstrated improved relative task
motion; the measured Z cross-motion is substantial. Do not keep adding gravity,
integral, inverse motion scaling or gains to force this trial to pass.

End this comparison with a negative local-motion result. Any further repair
should stay limited to J2/J4 load/friction/drive evidence and a separately
reviewed test, rather than repeating the same Cartesian path indefinitely.
No further motion was automatically executed. The model-only process was
stopped; hardware remains active supporting the final commanded pose.

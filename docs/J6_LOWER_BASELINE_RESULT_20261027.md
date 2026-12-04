# J6 Lower Baseline Stage

One approved stage to establish a lower J6 baseline before a possible
normal-amplitude positive test. Only J6 reference changed; other six references,
MIT gains, gravity scale/caps and driver27848 remained unchanged. Left remained
inactive/disabled and grippers excluded. No automatic positive test followed.

Evidence: `logs/j6_lower_baseline_35deg_20261027_1723/` plan, passive preflight,
raw CAN, execution, `analysis.json` and `mit_analysis.json`.

Fresh five-second stability/continuity checks passed. Current actual J6 was
approximately40.7deg. The proposed35deg reference and its eight-second path
passed484 model validity checks with0.05rad limit margin and unchanged gravity
caps. Predicted peak joint speed0.02720rad/s. No joint limit was changed.

Sender completed without monitoring fault. Encoded reference34.982deg,
last two seconds of endpoint holding averaged actual35.399deg: residual
reference-minus-actual approximately-0.417deg. Actual J6 movement-5.294deg.
Other joint mean changes at most0.021deg; feedback/FK TCP change
[2.740,-0.348,-0.729]mm. This was a joint diagnostic, not a fixed-orientation
Cartesian movement or external physical accuracy measurement.

J6 still moved across0.175deg during the final five seconds of endpoint
holding. Therefore do not describe the entire holding interval as stationary
or use sender completion as an arrival gate. The subsequent ten-second
post-publisher window had zero J6 position span at encoder resolution and
XYZ spans[0.121,0.061,0.092]mm. Final J6 was35.310deg, with0.328deg residual
error. Its prospective +5deg target40.310deg is separately recorded in
`analysis.json`; this later state must be used
for the next test, not the earlier endpoint mean or nominal35deg.

The negative endpoint's decoded P approximately-0.1046, FF+0.03175 and reported
effort-0.0828 SDK units do not independently establish shaft torque or friction.
No root-cause or general precision claim follows from this move.

Driver retains the new approximately35deg reference, with actual feedback
above that reference. No enable/disable, reset, gain increase, descent,
closure or positive5deg probe was performed. Model-only MoveIt was stopped.
Any positive test requires fresh feedback, independent endpoint verification
and another reviewed trajectory; the new lower baseline does not authorize
automatic execution. A +5deg target from the settled feedback is expected
near40.3deg and must still pass the unchanged limit checks.

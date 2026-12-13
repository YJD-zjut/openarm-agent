# V0.7 · sensorimotor prediction and reuse

Run ./sim learn07 and ./sim search07 once each in a new simulation checkout with assets and the existing local 32K low temperature-zero service. Independent output subtrees, no modification of prior runs. V0.6 record d=+50 mm up decreased the centroid row and the horizontal search moved mostly vertically. The hidden inputs were identical across colors. A prediction and B discovery have different information sets.

## A · prediction and action selection

Home and six ±16 mm translations checked on development center. Six new training interactions repeat the known pose, reset between samples. No target coordinates used by predictors. Save candidate predictions before physics. Offline compare to actual RGB centroid shifts and encoder FK displacement. Geometry projects a median-depth proxy using nominal translation, wrist rotation and intrinsics, static target. The visual centroid is not a tracked material point. Estimator-only +20 degree optical roll stress test, not a sensor change. Ridge regression (1e-6 m²) updates after each valid action with actual translation and measured displacement, or geometry residual. Save weights after each interaction. Use epochs 1,3,6 on eight frozen randomized layouts, last four with changed initial position and ±0.15 rad yaw. No testing updates. Simple local model uses Base displacement only. No near-zero scores for unavailable actions.

Each layout has a preset pixel reticle independent of target coordinates. Select among feasible actions by smallest predicted final distance to it. Evaluate against independently stepped branches from the same observation. Report pixel L2 error, positive dot product direction (zero is failure), final distance, best feasible candidate matches and within 40 px. Missing actions unscored with explicit counts. No model calls in A. Include collection plus update cost. No claim of lower real task latency from counterfactual candidate ranking. All groups share rollout costs.

## B · hidden color search

Eight simulations in four paired layouts. One color each. Same cropped wrist images, calibration and feasible options. No object position, target map or privileged state. Estimate coverage under uniform masked pixels at three fixed depths by reprojection. Compare choosing maximum area directly, local Qwen4 choosing from feasible set, and same model also reading coverage numbers. New isolated RGB classification after successful movement. No correction. Score >=100 visible pixels by V0.6 diagnostic, joint color and selection, movement and time including failed attempts. Compare paired orders. Fenced JSON accepted separately. Coverage does not use the mapping learned in A. Prior masks and the designed option set are engineering priors.

## Transfer checks

Original S0, not learned control. F2 replays V0.5 2502/2508 with same budget, plus new P4 and absence. V0.4 physical windows and V0.5 absence rule. No training, demonstration, contact label feedback or hardware access.

# J6 Existing Evidence Review

Offline review only. No new motor queries, motion, driver stop or parameter
changes. The actual runtime remains the J6 positive-test final holding target;
historical documents' descriptions of stopped drivers are not current status.

## Already Completed Checks

- `logs/j6_diagnostic_parameters_fresh_20261026_01.json`: all17 allowlisted
  diagnostic replies were obtained with the driver stopped on October26.
  CTRL_MODE1, PMAX12.5, VMAX30 and TMAX10 matched the tested J6 SDK.
  This is historical evidence, not a fresh October27 register verification.
- Other diagnostic values include OC_Value0.8, KT_Value0 and IQ_c12500.
  Their instance/firmware-specific physical semantics remain unverified;
  do not treat them as a proven0.8A cap, failed torque constant or2500mA cap.
  KP_APR/KI_APR must not be substituted for the MIT packet gains.
- The October26 camera-removal comparison changed positive endpoint error
  from1.749 to1.728deg, approximately one position tick. Bracket removal was
  not confirmed. This does not support camera mass alone as the explanation.
- Disabled manual motion on October27 crossed the previous39.7deg endpoint
  and spanned approximately-45.82..+45.67deg with user-reported smooth motion.
  This excludes a fixed hard stop there in that configuration, not all loaded
  interference or friction.
- Previous +10percent J6 Kp comparison did not improve its endpoint at the
  recorded same absolute target; starting states differed. No basis exists
  for automatic further gain escalation.
- Today's isolated negative/positive tests confirm unequal actual-relative
  small-motion response in this posture. The newest negative endpoint error
  was0.147deg; positive0.964deg. This does not itself identify a motor defect.

## Avoid Duplicate Work

Do not repeat the same encoding read, camera removal, manual sweep or same-pose
microprobe as if these had not already been performed. There is no identified
J6 encoding mismatch to repair from the available records. Reported effort
tracks broad PD trends but does not independently verify shaft torque or
internal current headroom.

## Next Hypothesis and Finite Comparison

Hypothesis: wrist configuration/load direction affects the J6 small-motion
equilibrium. The useful next comparison is a different reviewed wrist posture
with unchanged payload, MIT gains and action definition, rather than another
same-pose repetition or unexplained motor-register write.

An offline stock-model check of existing historical approach waypoints gives
unscaled J6 gravity approximately-0.051 SDK-model units at waypoint1 versus
-0.016 at waypoint2 and-0.0125 at today's saved endpoint. These are different
multi-joint configurations and different J6 angles, not yet a matched
experiment. They are not physical load measurements or proof of an unloaded
pose. No new path or collision approval follows from these numbers.

Use existing ready/observation route evidence to select one candidate, then
review a fresh-state approach and a matched absolute J6 target interval with
all other references held at that candidate. Each endpoint must be evaluated
independently. At most one posture comparison should precede a decision; do
not start an open-ended posture/gain search. If the historical route cannot
support a bounded clear approach, report that specific issue rather than
inventing an unreviewed transition.

Improvement would support configuration dependence; persistence would justify
focusing on the motor/drive response. Neither outcome distinguishes friction,
load-model error and firmware behavior by itself. A physical comparison needs
separate approval after a concrete route/target review; none was executed here.
Do not disable the current raised arm or run raw register reads beside the
active SDK, whose shared state parser can misinterpret parameter replies.

35 existing reader/decoder tests passed during this offline review. Raw data,
calibration, URDF, control parameters and running driver were unchanged.

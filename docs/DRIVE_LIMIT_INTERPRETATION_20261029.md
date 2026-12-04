# Drive Limit Interpretation

Offline source/document review only. No live register reads, gain/FF writes,
mode changes, movement or controller transitions.

Manufacturer-authored manual content hosted by Enactic distinguishes the MIT
torque/current-loop interface from cascaded position-speed mode:
https://damiao.enactic.ai/en/products/hardware/dm-j8009p-2ec-v1.0/
This documentation does not identify the exact physical revision/firmware of
the installed motor. The actual motor identity must not be inferred from the
SDK enum alone.

The register appendix in the DM-J4340P manual labels PMAX/VMAX/TMAX as mapping
ranges and IQ_c1 as a current-loop enhancement factor, not a current cap:
https://damiao.enactic.ai/en/products/hardware/dm-j4340p-2ec-v1.0/
OC_Value is a protection-related value with range0..1; this page does not
provide a firmware-matched conversion to amperes for this robot. Consequently
the historical J6 IQ_c1=2500 must not be interpreted as2500mA, and OC_Value=0.8
must not be interpreted as0.8A. Applying the 4340 register description to this
J6 firmware remains a cross-model inference, not independently verified J6
semantics. No protection, loop or calibration register should be changed.

The 8009 documentation lists nominal/peak ratings, but these are not a measured
online torque reserve or confirmation of configured protection thresholds.
No reported fault and PD-like effort telemetry do not rule out internal
limiting. Conversely unknown internal limiting is not evidence that limiting
caused the observed error, and should not indefinitely block every subsequent
offline analysis or bounded test design.

## Scope Decision

Do not try to fix tracking by increasing TMAX/OC_Value/IQ_c1, enabling an
integrator, or switching driver mode. Preserve the corrected software VMAX
profile and the actual-load record. Any later single-variable gain proposal
must quantify the change in transmitted P term from the recorded error range,
preserve a rollback artifact and require a cold safe handover. It cannot be
justified solely by public example gains or nominal motor torque ratings.
The paired data supports loaded/history-dependent equilibria but does not
identify a guaranteed effective numeric gain; no gain candidate or additional
physical test is deployed or authorized by this review.

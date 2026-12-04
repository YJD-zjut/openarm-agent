# Reverse Reference-Path Result

User approved the re-screened reverse traversal; the previous refused attempt
remains preserved. Evidence: `logs/vmax10_reverse_x20_execution_20261029_02.json`.
Eight-second reverse plus ten-second observation completed without a reported
guard fault. No subsequent movement, disable, gripper or automatic reset was
sent. The right driver retains the returned reference.

Encoder/software-FK displacement during reverse was approximately
[-9.67,+1.58,+10.46] mm. Comparing final actual state against actual state
before the original forward trial gives [+3.05,+1.16,+4.10] mm, norm about
5.24 mm. Original reference positions were restored within command encoding
resolution, but actual state was not restored. Joint actual round-trip
differences J1..J7 were [1.05,0,-0.044,0.022,0.590,1.202,-0.022] degrees.
The earlier J6 change during the waiting period is included in this round
trip; do not attribute it all to the reverse motion itself.

During reverse J1 actual moved only-0.044 degrees versus reference-1.268;
J6 actual moved-0.481 versus reference-1.639. J2/J4 actual moved+2.929/+5.574
degrees versus references+4.393/+7.453. As previously noted, these ratios
alone conflate initial reference offsets with loaded motion response.
After publication stopped the recorded first-to-last FK change was about
0.064 mm, not a verified physical emergency stop or long-term hold guarantee.

This paired trial supports path/history-dependent actual tracking, including
direction asymmetry, rather than exact reversible positioning. It does not
separate friction, load-dependent equilibrium, gravity-model errors or drive
internal limits; no single-joint failure or specific gain repair is proven.
Metrics are encoder plus model estimates with non-simultaneous motor samples,
not independent measured Cartesian accuracy. No fresh gain/FF adjustment or
further physical test is authorized by this result.

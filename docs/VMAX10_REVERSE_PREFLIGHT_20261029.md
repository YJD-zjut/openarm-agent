# Reverse Trial Preflight Refusal

Operator approved one reverse traversal. The sender stopped during preflight;
`logs/vmax10_reverse_x20_execution_20261029_01.json` contains only preflight
rows, no motion phase. No reverse trajectory was published. The existing
hardware reference was unchanged and the driver remains active holding it.

Offline comparison of that capture with the planned start found J6 actual
changed +0.0030518 rad (approximately0.175 degrees), just beyond the existing
0.003 rad start-consistency threshold. Other actual differences were no more
than one encoder step; all retained command positions matched the plan.
The raw result's fault string is empty because the original assert lacked a
message. Assertions have now been labeled for any separately reviewed future
attempt; the existing evidence and thresholds were not changed.

The brief post-forward stable window did not guarantee no subsequent position
change during planning and approval. This observation alone cannot distinguish
slow tracking, changed load or measurement behavior and does not prove a
large unsafe drift. No threshold relaxation, target reset or automatic retry
was performed. Reassess present stability and re-screen from fresh actual
feedback before any further movement.

## Follow-up Passive Hold Observation

`logs/right_hold_after_reverse_refusal_20261029.json` records ten seconds of
passive command/feedback traffic, with no transmitted query or motion.
J6 was approximately0.71508..0.71546rad, spanning one encoder step0.00038148
rad; it did not continue the earlier0.00305rad change over this window.
All recorded command positions and feedforward values were constant.
This supports a changed, subsequently stable actual state, not a definitive
diagnosis of friction, load, thermal behavior or controller drift. The stale
start refusal was appropriate; do not relax its threshold. A new reverse
review may use the fresh stable actual state while retaining the unchanged
absolute command path, with no support reset and separate execution approval.

# D050–051 [Scientist][HC] interrupted batch

Frozen d576653e. S014 contact lock prevented queued launch. Separate review
confirmed its terminal execution, closed session and worker exit; S014 remains
isolated. Started unrelated ES10 worlds separately, no action resubmitted.
D050 unpaired step-only arm +29.061 mm X after handoff, 7790 tokens.
D051 one 1224-token review_at(20), fixed pick through step 81. No second
request, no model transfer decision. Stopped before D052–057.

The pre-fix attach compared a list with validate_batch's live tuple. The
archived JSON list had passed offline checks. Reproduced mismatch on actual
first response; check.py TIMING_SIMULATION now requires both representations
to yield the same bound read, without accepting wrong IDs. Engineering failure,
no evidence of refusal or model limitation. No change to physical permissions.
Scientist implementation/execution, Monitor independent review pending.

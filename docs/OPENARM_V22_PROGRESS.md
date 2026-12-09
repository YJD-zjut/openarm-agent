# V2.2 first implementation increment

This increment is incomplete and is not a commissioned V2.2 robot release.

Implemented post-opening same-goal fresh planning through the existing MoveIt port. It archives the original plan/review, replaces the unexecuted plan and updates original bundle hashes. Opening and arm movement remain separate original operations. The original 0.01 rad actual-start condition is unchanged.

Accepted same-frame support estimates are retained on the selected candidate and can supply initial candidate attachment collision geometry while preserving grasp/alignment target poses. Rejected support estimates are not promoted. Existing attachments are still returned unchanged, so this increment does not repair the current already-attached trial.

Current failed trial has no automatically accepted support estimate. The manually selected visible top/table regions give 49.76 mm local height, but their absolute registration is unverified. No measured updated attachment or full Lift success can be claimed.

Pending V2.2 work includes reference reuse across nominal-to-measured Lift start, complete offline current-trial carried collision replay, observed support fitting on the saved visible regions via the production estimator, and closed-state Lift recovery. No collision allowances, control limits, or feedback scheduling were modified. No robot command was sent.

Existing tests exercise mocked opening feedback and production MCP orchestration as well as synthetic support geometry. They are not evidence of real V2.2 pickup.

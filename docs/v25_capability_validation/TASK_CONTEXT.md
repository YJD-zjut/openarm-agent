# Persistent experiment task cursor

Parent 68d272c. Launcher syntax (in normal robot environment):

```bash
integrations/codex_openarm_mcp/bin/openarm-experiment --confirmed --experiment-id <existing_trial_id>
```

The explicit trial-directory ID is passed to MCP as OPENARM_EXPERIMENT_ID. It is not generated anew on MCP restart. AttemptJobs still stores all identities under the original global directory and shares active.json; only current.json is task-scoped under tasks/<id>/. Saved successor edges include task_id, so two trials' operation_number=1 do not alias. A legacy/no-ID launcher retains exact old behavior. Historical explicit IDs remain queryable. No old file, lock or receipt is deleted. Restart with the SAME ID queries the SAME operation; a new ID is an intentional new experiment, never proof of physical readiness.

Shared active lock takes precedence over any trial cursor, including unknown/owner-unavailable work. New trial identity does not clear StageEvidence, retained references, bundle claims, interruption or release markers. The existing basic worker already reads StageEvidence; it now returns actual_stage_unconfirmed before planning if that existing evidence says unknown. This is necessary for the specifically approved cross-task unknown-state invariant, not a new uncertainty framework or a new precision gate. Existing original state/scene/path admission remains required. Reconciled interrupted state is distinct from unknown; this change does not manufacture a reconciliation.

Tests: legacy finished parameter error does not contaminate new trial, same-task restart/response loss is idempotent, successor edges are task-scoped, active/unknown locks remain global, explicit old IDs remain readable, invalid path IDs are rejected, unknown physical stage cannot plan a basic action. Full regression 595 passed before the final result metadata-only task_id inclusion; final targeted rerun recorded separately. No controller or task accuracy parameter changed.

No unconditional auto-retry, task scheduler, extra process, high-level Agent or new MCP tool added. Numeric field length/pattern is for filesystem identity, not robot capability.

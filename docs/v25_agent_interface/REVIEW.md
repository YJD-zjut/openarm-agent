# Agent capability scope and E3 interface correction

Baseline: `6810f9f3578d62fe646793e9073f3856604c5a76`. Historical data: `328d058`.
No controller, motion tolerance, velocity, collision/ACM or grasp algorithm changes.

## What the actual E3 session showed

In `v25_e3_active_observation_001_20261210`, the model discovered OpenArm metadata,
received an injected `execute_robot_action` definition, then called only
`get_robot_snapshot` and `get_available_skills`. The injected native definition was:

```ts
mcp__openarm_readonly__execute_robot_action(args: unknown & unknown)
```

Thus the tool name/description WAS visible, but the action-dependent conditional
JSON Schema did NOT survive as usable named TypeScript parameters. Backend tool
existence is not evidence of complete model-side schema visibility. The old
`first robot validation pending` description was also stale after E2-004/005.

The recorded graph phase was `general`; only `stop` was admitted by the grasp
graph. This was not an actual generic-action collision/feedback rejection. No
relative action or motion plan was requested. The model incorrectly treated this
branch as sufficient reason to stop an observation task. This establishes an
interface/tool-selection failure, not a control-performance failure.

The red region had 6243 valid depth pixels / 54.2492% for D435, versus 4297 /
92.0523% for D415. The wrist image clearly shows the top and left face; a finger
only overlaps part of the right side. Neither a fraction nor missing depth proves
occlusion as the cause. Both absolute support and spatial coverage, depth
structure and geometry fits matter. No independent full-object fit or causal
occlusion measurement was made in that trial.

## Minimal changes

* `execute_robot_action` discovery uses a flat, typed, named-field schema. Its
  existing action-dependent strict schema is still validated **before** allocating
  an operation/job/lock, and again by the existing worker. Removing model-visible
  `allOf` does not permit mixed gripper/motion fields, missing frames, missing
  closing evidence or bypass physical checks. Translation and rotation descriptions
  use independent property dictionaries so units cannot overwrite each other.
* `get_available_skills` explicitly describes the optional grasp graph. Existing
  phases, choices and admissions are unchanged. Production results separately
  state whether independent basic actions are registered/armed and that their
  feasibility was **not checked** by this graph query. No generic action is
  pre-authorized or automatically selected.
* `get_operation_status` is a read-only compatibility alias for the same
  AttemptJobs query, identity, locks and historical records as
  `get_grasp_attempt_status`. It adds no scheduler or operation state. The launcher
  exposes both. A neutral name is the only added tool name.
* Capability descriptions now cite supervised E2-004/005 successes, while retaining
  unverified workspace-wide/payload scope. Historical pending descriptions are
  corrected in the live tool, worker result and short AGENTS capability section.
* Snapshot decision mode retains both RGB views, depth counts/fractions/quantiles,
  paired FK, measured slide, predicted jaw geometry and uncertainty. General rules
  no longer instruct every task to enter grasp preparation. Optional verbose
  grasp guidance remains in full snapshots. Actual closure and collision checks
  are unchanged.
* The general-action result explains `contact_or_empty_close_unconfirmed` as
  object/contact uncertainty, not unknown arm execution. It does not assign
  `holding_state=empty`. Latest evidence must support the Agent assessment.
  Existing contact_candidate, sticky pending contact, attachments, release_pending,
  old-snapshot and genuine unknown-execution protections remain intact.

## Verification and reproducibility

`replay_e3_001.py` reads original archived tool records, injects the recorded stage,
and invokes the production MCP handler without any robot reader/action endpoint:

```sh
integrations/codex_openarm_mcp/.venv/bin/python -I \
  docs/v25_agent_interface/replay_e3_001.py \
  --calls /path/to/v25_e3_active_observation_001_20261210/tool_calls/calls.json \
  --output /path/to/replay
```

Before and after: physical phase `general`, grasp graph choices `[stop]`, no
execution authorization. After: independent actions are explicitly registered,
phase-independent and not checked. This is a contract replay, not a prediction
that the model will choose correctly.

608 MCP regression tests passed. Targeted cases verify strict pre-job rejection,
neutral/legacy queries returning the same identity without redispatch, graph-only
stop scope, and evidence-based empty assessment after unconfirmed empty-close.
The contact_candidate negative case still rejects movement without carried geometry.
Existing unknown/release/snapshot/collision regressions remain passing.

A disarmed native Codex metadata audit (no robot observation/action calls) confirms
that named fields now appear in the converted tool declaration, including frame,
translation, rotation, gripper command, holding assessment and successor identity.
The final SDK tools/list export checks metre/radian descriptions. Exact native
before/after definitions, SDK schemas, replay inputs/outputs, test output and diff
are preserved under `experiments/v25_harness_semantics_20261210/` and the private
experiment archive. Raw records are kept out of the public source repository.

## Live validation boundary

E2 successes are accepted and will not be repeated. E3-002 uses the original
conditional natural-language observation task, with no numeric goals or suggested
motion tool. No movement can be a valid observation judgment if justified by the
actual evidence; it is not viewpoint-adjustment success. A separate ordinary task
explicitly asks for a different view, still leaving action choice and parameters
to the Agent. New actions must use current observation/feedback and original guards.
No dedicated active-observation skill, fixed sequence or controller tuning is added.
Live outcomes must be reported separately from these offline results.

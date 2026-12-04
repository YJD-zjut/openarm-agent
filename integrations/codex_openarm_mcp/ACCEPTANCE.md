# Stage 3.1 acceptance — 2026-12-01

## Scope and environment

- Adapter self-inspection only. No RobotBridge/ROS/CAN/GPT connection and no
  robot, gripper, controller, planning-scene or trajectory commands.
- System Python 3.10.12 unchanged. Python 3.11 was not found at the inspected
  common paths. Existing Python 3.12.13 created a new local `.venv`.
- Official PyPI `mcp==2.3.0` metadata declares Python >=3.10. Tested runtime:
  Python 3.12.13, MCP 2.3.0, MCP types 2.3.0, AnyIO 4.16.0, pytest 9.2.0.
- `requirements-py312.lock` records the installed dependency snapshot.
- `pip check`: no broken requirements found.

## Executed acceptance

Command in this directory:

```bash
.venv/bin/python -I -m pytest -q --junitxml=acceptance.junit.xml
```

Final result: **47 passed in 5.36 seconds**, zero failures/skips. The JUnit
artifact records individual cases. Forty tests cover configuration and the
read-only boundary; seven cases cover local process/stdio integration and CLI
diagnostics. Tests were actually executed, not inferred from source inspection.

| Requirement | Actual result | Evidence type |
|---|---|---|
| Start MCP Server and connect client | Passed | Official SDK client + real local stdio Server process |
| Discover tools | Exactly the two approved tool names | SDK discovery and raw JSON-RPC |
| Call both tools | Passed, stage 3.1/self-only outputs | Actual local stdio round trips |
| Reject invalid arguments | Extra fields rejected; wrong argument type returns protocol error | Actual JSON-RPC calls; sentinel values not echoed |
| Reject unregistered/action tools | Denied; no dispatcher/backend selected | Unit tests and actual stdio request |
| Recover from tool exception | `internal_error`, then successful status/ping | One Mock function failure in a real stdio test process |
| Keep stdout protocol-only | All captured stdout lines parse as JSON-RPC, including after exit | Actual pipe capture; Mock stray print appears only on stderr |
| Enforce read-only boundary | Import allowlist, fixed dispatcher, runtime denial tests passed | Static AST checks + separate guarded Python process |
| Repeat startup/shutdown | Three SDK client/Server cycles passed | Three independent real local process cycles |
| Invalid configuration/help/CLI errors | No stdout diagnostic leakage or sentinel disclosure | Actual subprocess runs |

The runtime probe checks rejection of child process creation, IP/CAN socket
creation, DNS and all listed robot/action import roots, and then successfully
calls both allowed self-inspection functions. Audit restrictions are also
installed by the production Server used in stdio integration tests.

No real robot data was simulated and labeled as live. RobotBridge, images,
depth, joint/TCP state, Skill Graph and task-history integration remain
**NOT IMPLEMENTED / NOT ACCEPTED** at stage 3.1. Codex Profile discovery is
also not tested here; no GPT/API test call was made.

## Issues encountered and resolved

1. Inherited ROS `PYTHONPATH` caused the initial pytest launch to discover
   system ROS plugins and fail on a missing dependency. No ROS node started.
   Python isolated mode (`-I`) keeps the independent environment separate;
   final Server test subprocesses also use `-I` and the installed local package.
2. Under the current restricted execution sandbox, SDK stdio initialization
   timed out. A minimal AnyIO threaded read also failed to complete, without
   Adapter code. The same tests passed outside that sandbox with explicit
   execution approval. This identifies an execution-environment limitation;
   the exact underlying syscall cause was not measured. No Adapter guard was
   relaxed in the passing tests, and no persistent sandbox setting was changed.
3. A Mock buffered `print` initially escaped to stdout at process shutdown
   after SDK descriptor restoration. Redirecting Python stdout to stderr while
   serving prevents this; the final capture test passes, including shutdown.
4. Malformed tool parameters are validated using an SDK params subclass with
   hidden input values. Internal errors and diagnostics use fixed messages,
   preventing the Mock credential sentinel from entering protocol/log output.

## Files and settings preserved

Before/after SHA-256 and `mtime_ns` comparisons passed for all five files:

- `~/.codex/config.toml`
- `~/.codex/auth.json`
- `~/.codex/openarm.config.toml`
- `~/.local/bin/openarm-codex-token`
- `~/.config/openarm/gpt_api_key`

No original OpenArm source was edited. All new source, dependencies, docs and
acceptance artifacts live under `integrations/codex_openarm_mcp/`.

## Limits and next step

The audit guard protects the fixed Server process; it is not an OS sandbox
against arbitrary hostile Python or modified dependencies, and does not govern
the parent Codex shell. No arbitrary-code or transport forwarding tool exists.
Only Python 3.12.13 was tested. Source interpreter availability is a deployment
dependency. Restricted-sandbox stdio remains an environment limitation.

Stop after stage 3.1. Stage 3.2 requires separate authorization for a fixed-route,
read-only RobotBridge reader, timestamp/error contracts, replay tests and then
real read-only acceptance. Do not add robot tools or update any Codex Profile
as part of this acceptance.

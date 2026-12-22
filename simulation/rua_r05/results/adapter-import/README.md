# R05-I00 optional body-wrapper integration [Scientist][HC]

Original optional implementations/tests: Monitor, source commits recorded with
full file SHA in manifest.json. Integration, dependency audit and local tests:
Scientist. Independent review of this integration pending; Monitor paused today.
Not a new production baseline, body-control change or local/server motion test.

The five native simulation kernel files backend.py/model.py/plan.py/agent.py/
vision.py match Monitor's fixed eafdd2d **byte for byte**. Added wrapper modules
are copied exactly from that commit or3370925, preserving original authorship
and guards. Existing optional old common entries remain; default Panda path
is unchanged. No ROS/hardware adapter, server launch or model download occurs.
The native simulation constants/closed width are not widened or declared general
body capability; original unresolved physical limitations remain.

Optional common entry selections:

```sh
python -m rua_r05 openarm-semantic TAG EXISTING_VLM_PORT EXISTING_SAM_PORT
python -m rua_r05 openarm-body TAG EXISTING_VLM_PORT EXISTING_SAM_PORT
```

These are **prepared simulation commands, not executed or newly authorized
server/hardware commands**. They require the original OpenArm model assets,
its compatible environment and already validated local services. No ports are
started by the launcher. The body entry composes Monitor's existing BodyGeometry
and natural BarTask classes. Actual static setup confirms same config, prompt,
budget and every old tool; only optional body_geometry is added. No inference,
simulation instance, integration or networking in this setup check.

Initial original Monitor test invocation:22 tests,7 errors. One error was the
integration's omitted feedback_trial dependency; that exact file was then
included and isolated19 tests pass. Six semantic tests need original Monitor
image/snapshot files under its historical absolute path, unavailable here.
Their errors are preserved, **not relabeled passes** or hidden as skipped.
New launcher test and standard applicable suite total115 pass; this total does
not include those six missing-image tests or actual native multi-body behavior.

`python rua_r05/results/adapter-import/check.py` verifies all14 imported original
files and5 kernel files without executing/importing runtime or contacting a
service. Underlying explicit SAM worker has the original optional dependencies
and environment defaults; only selecting the semantic/body module imports them.
No claim all imports are globally side-effect-free, that server progress is live,
that weights are installed, or that actual tool calls/rendering/physics succeed.
Full live integration and independent physical validation remain pending.
S01225d4b91a and queued timing controls65db1365 stay in their own fixed trees.

Portable interface follow-up: rua_r05.test_semantic_fixture reuses the unchanged
Monitor test methods with an explicitly synthetic3×4 RGB-D fixture and mocked
transport instead of pretending to have the missing historical snapshot. All9
synthetic controls pass, including request/source/model/mask identity, stale
after polling, one-submit-on-transport-error, unchanged task/tools and malformed
mask shape. No HTTP/model/simulator is invoked. Applicable combined suite124
passes. This tests portable contract behavior; it does **not** resolve the six
missing-original-image verifications or establish SAM visual/physical accuracy.
Original copied test source and its historical failures remain untouched.

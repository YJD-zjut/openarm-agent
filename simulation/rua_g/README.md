# R03-G monitor · local isolated candidate

OpenArm base 52d7a3d. Only historical comparisons, offline computation and fake responses here. No service deployed. No new hardware or simulation trajectory. The old F entry remains a fixed control.

## Reproduce

From simulation/, use the existing sim Python with OPENARM_SIM_ROOT pointing to the existing model assets and FM-01 directory. Do not disable assertions. No test sends a model request.

```sh
export PYTHONPATH="$PWD:$PWD/..:$PWD/../src:$PWD/../integrations/codex_openarm_mcp/src"
python -m unittest -v rua_g.test_open rua_g.test_guards rua_f.test_contract
python -m rua_g.native_replay
python -m rua_g.history "$MANAGEMENT_REPO" "$V233_RESEARCH_REVIEW"
python -m rua_g.probe
python -m rua_g.replay
```

For the 65 historical tests use the MCP test interpreter and the archived generated/v10_bimanual_stock_gravity.urdf from V233 robot_model, SHA256 792f11cfb03ac051ff2c7478d10e4445e093cf9d0798f7d746d5f0f732c1034e. A clean worktree omits this generated file. From repo root run

```sh
PYTHONPATH="$PWD/src:$PWD/integrations/codex_openarm_mcp/src" python -m pytest -q -p no:cacheprovider tests/test_grasp_center_alignment.py integrations/codex_openarm_mcp/tests/test_{basic_actions,search_v24,search_v241}.py
```

For peer scripts set D to this directory, change to the indicated Scientist simulation directory, set PYTHONPATH with that directory first, alongside normal project dependencies.

```sh
# 8714562
python "$D/peer.py"
python -m unittest -v r03g_test r03re_test r03f_open_test r03d_duplex_test r03d_support_test r03c_delegate_test r03d_program_test r03c_terminal_test r03c_reads_test r03f_duration_test r03f_alignment_test.Alignment.test_bad_pair
# f93f4b4
python "$D/gs.py" GS01
python "$D/release.py" FS47 FS55 GS01
python "$D/clocks.py" C12b-D1 C12b-D2 D04-D1 D04-D2
# 2f860d8
python "$D/numeric.py"
```

## Future integration only

The OpenArm entry rua_g.open.execute(tag,case,goal) uses the existing local loopback bridge, native input builder and right-arm simulation. For optional measured patch axes use study.run with experiment=rua_g.queries.Queries(case,goal), model=rua_f.context.infer, limit=None. This adds a read-only query and thus changes the offered interface. Keep the two conditions separate. Neither is a Panda or hardware entry. A recorded profile is a compatibility check, not authentication. Use an isolated bridge instance, a new output directory and a new trial ID. Preserve earlier unknowns. No automatic retries.

The separate deploy/monitor/open_worker.py is intended for the existing inference_bridge launcher in place of query_tiles.py only in the isolated candidate. It imports the same tile implementation and schema-aware native boolean adapter. It needs the frozen native21.py from 07111e1 with sibling dependencies via RUA_FROZEN_NATIVE_WORKER and an operator-verified RUA_VERIFIED_CONTEXT. Check worker readiness, revision, capacity and real memory first. No default guessed capacity. The minimum of the validated deployment length, model text position bound and optional tokenizer bound is an upper bound, not a GPU capacity measurement. Template and image processing happen before counting. Exhaustion ends that session, never silently trims images or retries. A single output may exhaust the remaining space or the HTTP wait. Use bridge archives to distinguish server completion from receipt. Recheck actual service and independent deployment before any new run.

Query candidates reflect the chosen local axes and assumed geometry. No geometry result is an execution ticket. Offline full-world collision samples in probe.py must never be used as perception or as proof of safe execution. Only measured patch data is exposed by queries.py. Separate offline scoring scripts from the agent. See evidence/ and the management report for limitations and provenance.

From Scientist dccea03 simulation/ run python /path/to/rua_g/gs.py GS01 GS02 GS03 GS04 GS05 GS06. GS02 is a frozen interrupted run. The checker validates the archived compressed bytes against their manifest and checks complete rows only, without assuming a valid gzip trailer. Run peer.py against c96a340 for the first-partial counterexample. In this branch run python -m rua_g.carry with the same OpenArm FM-01 assets as probe.py. Controls perturb scratch data only. Simultaneously changing the permitted object and retaining the old payload address intentionally creates an inconsistent planner configuration. The resulting support error concerns the neighbour, not the held object.

RegionQueries is a separate opt-in 14-tool condition. project_visible_region projects all valid native depth samples in the selected half-open image rectangle onto a user-provided Base direction. This avoids the top patch eligibility filter only for measurement. It does not segment or grant permission. Historical snapshot provenance is explicit. Reproduce with python -m unittest -v rua_g.test_region using the FM-01 archive. Run routes.py from Scientist simulation/ at 1f09d13. It uses synthetic boxes, two static samples, injected points and a mock actor, distinct from any real task. The missed midpoint is a resolution counterexample, not proof that the real path uses this spacing.

Scientist 3501838 independent review from its simulation/ directory. Set D to the absolute path of this rua_g directory.
Run both checks, the first authenticates files against Scientist's manifest and the second checks clock and dispatch semantics:
```
python "$D/gs.py" GS07 GS08 GS09 GS10 GS11 GS12 GS13 GS14 GS15
python "$D/handoff.py" GS07 GS08 GS10 GS11 GS12 GS13 GS14 GS15
python "$D/release.py" GS09
python "$D/tiles.py"
python "$D/lag.py"
```
The clocks are host-local. The first measured change includes residual motion and is not itself an estimate of causal effect. Compressed solved forces, terminal geometry and wire arguments describe distinct instants. Simulated contact forces are not hardware measurements.

From cf8a213 simulation/ with D pointing at this directory:
```
python "$D/gs.py" GS16 GS17 GS18 GS19 GS20 GS21
python "$D/handoff.py" GS16 GS17 GS18 GS19
python "$D/live.py" GS21
python "$D/cases.py"
python "$D/sweep.py"
```
Use all checks together. The legacy printed counter named unknown counts isolation events, including known interruptions. Use the terminal unknown flag and matched receipts for classification. The live checker binds raw shift_world to the resolved absolute execution and checks the latter as original_move in the returned tool message. Original model decisions must be taken from the original response, not this resolved field.

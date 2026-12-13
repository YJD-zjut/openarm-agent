# V0.10 simulation integration and handover

Production reference 126c30e8da2d13a6a35c2ff4699d4c9abe62d866, no differences under src and integrations against the development base. No process, control or production configuration changes. Local Qwen4, no hardware endpoints. Frozen comparisons in PROTOCOL10.md. Diagnostic variants remain separate.

|Boundary|V3.1|Shared or separate in this branch|
|---|---|---|
|Runtime|Codex stdio MCP, contracts.py and server.py|study.run local model, backend-specific camera names and system, same loop for Panda and OpenArm. No live dispatch.|
|Observation|snapshot_store, bridge_reader and scene_geometry.View require pairing and calibration|MetricView supplies aligned optical depth and calibrated rays to production inliers and geometry. Sim cameras have different pixel and depth conventions. Never emulate a live pairing.|
|Language and masks|scene_engine.SceneEngine and segment.segment, offline CLIPSeg or ROI|viewpoint10 uses production segmentation, cache by revision, text, ROI. Agent selects target. IDs expire with snapshot. No semantic identity persistence.|
|Grasping|scene_grasp.fit_target, planning.object_grasp, staged preview and source checks|Visible envelope, top-down widths, observed plane fallback, independent wrist match. Shape asset metadata used for simulation construction, safety and scoring only. No permission derived from a measurement.|
|Planning|planning_worker isolated MoveIt, execution_worker candidate_search, continuation and carried scene checks|SciPy and checked paths remain manipulation default. motion10 separately validates OMPL detours via MuJoCo. No replacement of loaded controller.|
|Evidence|action_effect, decision_evidence, attempt_result, execution_feedback, continuation identities|OpenArm delta and residual shared. Simulation receipt, attempt ID, post-observation and independent delayed physical evaluation. Panda reports normalized OSC command and actual position separately.|
|Experience|No live transfer|Monitor is per simulation sequence. No inter-body parameters. Wrist projection records only cross-checked observations.|

## Reproduction

Under simulation, in a clean checkout with .external and existing V0.9 dependencies, set V to the absolute sim_ws/v10 directory and install ompl==2.0.3 and opencv-python-headless==4.10.0.84 into V/lib for Python 3.10. Torch CPU and LIBERO use separate environments. Frozen dependencies in private desktop_10. Scripts create new run roots. Do not run against an existing archive. Qwen4 listens on loopback 11439.

```bash
export OPENARM_SIM_ROOT="$(realpath .external)" MUJOCO_GL=egl
export PATH="$OPENARM_SIM_ROOT/env/bin:$PATH" PYTHONPATH="$V/lib"
./sim tests
python -m unittest test_general09
python plancheck10.py
# Use the directory basename printed above for PLAN_RUN
python pathrun10.py "$PLAN_RUN"
python unified10.py
python score10.py
python volume10.py
python feedback10.py
python detect10.py
PYTHONPATH="$V/torchlib" "$V/cpu/bin/python" clip10.py "$V/clip"
python scorevision10.py
python transfer10.py
```

CLIPSeg CIDAS/clipseg-rd64-refined revision 999e0328d9e10b484360c477313983f9afdd7050. CPU torch 2.6.0+cpu. Same safetensors digest as production. Physical substitutes in assets10 are original rigid shapes, not scans. Mass 55 g, MuJoCo friction 1/.005/.0001. Arc has seven capsules, fruit one ellipsoid, flask two cylinders. Contact aliases map components of a single rigid body to one protected identity. They do not waive collisions with unrelated bodies.

Panda expects sim_ws/v10/benchmark with hf-libero 0.1.6 and LIBERO assets from lerobot/libero-assets at 0b3ea86be5fe169d0fd036ae63d1070ec09e90f6 under libero/libero/assets. Smoke test only. Only camera frames, calibration, simulation time and end-effector position cross the subprocess boundary. No benchmark leaderboard claims. No controller deployed outside either simulator.

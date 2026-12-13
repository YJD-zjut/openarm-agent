# Desktop 11 · simulation only

Use REVIEW10.md dependencies, with the existing sim_ws/env and isolated sim_ws/v10 environments. No ROS or hardware dispatch. Run in sim_ws/prod/simulation with local Qwen4 on loopback. The original trial directories must stay untouched. For a new machine convert the trusted bundled initial states once after verifying the input hash against desktop_11/initial.sha256.

```bash
export OPENARM_SIM_ROOT=$(realpath ../..) MUJOCO_GL=egl
export PATH="$OPENARM_SIM_ROOT/env/bin:$PATH" PYTHONPATH=.:../../v10/lib
mkdir -p ../../v11
PYTHONPATH=../../v10/torchlib ../../v10/cpu/bin/python - <<'PY'
import glob,torch,numpy as np,hashlib
f,=glob.glob('../../v10/benchmark/lib/python*/site-packages/libero/libero/init_files/libero_spatial/*from_table_center*.pruned_init')
assert hashlib.sha256(open(f,'rb').read()).hexdigest()=='27d5b81d739f969e40c72b6c88699e57a91ea61209946b21c593aae5990689cb'
with open('../../v11/pruned_init.npy','xb') as out:
    np.save(out,torch.load(f,weights_only=False))
PY
python tests.py
python loaded11.py .18 51 .006
python trial11.py repeat11 p3 p4 0 1 2 3 c2 c1
python score11.py repeat11
```

Panda indices are zero based. Only agentview, wrist RGB-D, camera calibration, controller state and tracking errors cross the worker protocol. Raw frames are in numbered NPZs. Border ticks are on model-facing PNGs only. Replay by reading successive NPZ frames and evaluation/trace.jsonl for offline analysis. The trace includes OSC actions, states and the environment predicate. Continue past first success for release and retreat diagnostics. No leaderboard comparison.

Both adapters expose snapshot, state, locate, preview, execute, status and place via study.run. Preview is bound to an observation. Position commands on Panda use feedback OSC with per-step saturation and residual stop. Opening alone gives only a load hypothesis. Its free-space controller has no OpenArm-equivalent path or support guard. Use only within this simulator. OpenArm takes a metric destination and Panda takes a currently observed support ID. Panda uses local rim or section candidates, OpenArm retains wrist agreement and physical protection. Neither handles arbitrary normals. No cross-body parameter reuse.

Keys 0–3 reuse the four V10 layouts. c1 and c2 are separate one-object development scenes with 4 s extra settling. The curved adapter uses observed radial or slice fits. Loaded11 is a deterministic obstacle test with a selected blue surface. Margin in metres applies to the barrier against block and finger geometry in the planning copy. Physical simulation retains all original guards. OMPL is only used on blocked free transfers. A waypoint route can still cause tracking or slip failures. Recheck seeds in separate processes. Use replay.py with the recorded OpenArm run directory.

The original model, monitor and body-specific learning code remain available. No new learning claim. The fixed-depth rim pinch, world-up assumption, partial surface bounds, target-centre proxy and fallback IK are limiting assumptions. Next isolate settling, placement stability, target tracking and mixed-object wrist verification before adding new skills.

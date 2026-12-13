# RUA V0.12 • simulation only

See REVIEW11.md and PROTOCOL12.md. Code anchor ef2dcd4. Historical Panda state files and V11 trials are preserved. No changes in live execution, ROS or Basalt. This version audits perception and controller assumptions before changing frozen capabilities.

## Reproduce
Work from simulation with the previously verified V10 environments and local model. Use a separate clean workspace when producing data. Ensure the full pinned LIBERO assets are present (lerobot/libero-assets revision 0b3ea86be5fe169d0fd036ae63d1070ec09e90f6, including living room, food packages and rack). Use the trusted packaged .pruned_init files with CPU torch. Verify hashes against the private manifest first.

```bash
export OPENARM_SIM_ROOT=$(realpath ../..) MUJOCO_GL=egl
export PATH="$OPENARM_SIM_ROOT/env/bin:$PATH" PYTHONPATH=.:../../v10/lib
mkdir -p ../../v12
sha256sum ../../../openarm-rua-local/models/*basalt >../../v12/model.sha256
# Once only, no overwrite of existing converted states
PYTHONPATH=../../v10/torchlib ../../v10/cpu/bin/python suite12.py prepare
python suite12.py frozen12
python score12.py trials
python workspace12.py
LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg) PYTHONPATH= ../../v10/benchmark/bin/python oracle12.py
```

The original frozen12 batch had eight missing-asset starts. recover12 includes only cases with no original run.json and a startup error. Use a fully installed environment for fresh runs. Both batches use identical tasks and policy. Scores reject duplicates. Do not merge engineering replays into this denominator. The original launch and recovery wrappers are archived.

## Separate sensor and identification probes
Start with V11 runs 240e1e, dd0a2d and fe1473 and training sessions runs/fused11/p3 and p4 with their run directories. Temporal replay reconstructs RGB-D from saved physical states. Only images, calibration and timestamps go to detection. Nominal and partial surface fits are diagnostic only, and confer no motion authorization. Fit residuals are not confidence bounds. The transverse drift reference in check12 is privileged and offline.

```bash
python temporal12.py 240e1e dd0a2d fe1473
python check12.py
python judgment12.py generate
python judgment12.py extra
python judgment12.py ask
python score12.py decisions
python counter12.py
python response12.py
```

The optional tool reads already collected evidence. It does not acquire a new physical sample. Costs of collecting observations are separate. Cases 7–9 change rolling resistance after 450 ms, before the window. Avoid replaying those trials as physical replications without restoring that intervention. The same actual trajectory repeated via different replay paths is not a new sample.

Panda identification estimates a one-step translation in metres using capped OSC commands and (optionally) preceding observed EEF motion. Zero previous increment initializes each segment. No direct labels for contact or task progress. The serialized trace contains evaluator fields, and the feature extractor reads only the issued control vector. Models are local to Panda. Frozen and never used by the policy. This tests transfer of a regression idea, not learned OpenArm coefficients or autonomous learning.

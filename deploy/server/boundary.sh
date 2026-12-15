#!/bin/bash
# Offline, CPU only. Test the original model tokenizer/template, actor schema and identifier validation.
set -euo pipefail
D=$(cd "$(dirname "$0")" && pwd -P)
source "$D/isolate.sh"
export CUDA_VISIBLE_DEVICES='' TOKENIZERS_PARALLELISM=false
export OPENARM_SIM_ROOT=$P/releases/b0836c03ace87745a5d9142bfeba4fe4d8fe3027
export MUJOCO_GL=egl
V=$P/envs/vlm-s9/bin/python
cd "$D"
"$V" -B test_native21.py
"$V" -B boundary_test.py "$P/models/Qwen3.5-4B" -v
"$OPENARM_SIM_ROOT/env/bin/python" -B state_test.py -v

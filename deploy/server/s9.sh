#!/bin/bash
set -euo pipefail
D=$(cd "$(dirname "$0")" && pwd -P)
source "$D/isolate.sh"
[[ "$D" == "$P"/* && "$1" =~ ^(4B|9B)$ && "${CUDA_VISIBLE_DEVICES:-}" =~ ^[0-3]$ ]]
export MUJOCO_EGL_DEVICE_ID=$CUDA_VISIBLE_DEVICES
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
path="$P/models/Qwen3.5-$1"
[[ "$(realpath -e "$path")" == "$path" ]]
log=$(mktemp "$P/results/S9-$1-XXXXXXXX")
echo "$log"
"$P/envs/vlm-s9/bin/python" -B "$D/s9.py" "$1" "$path" smoke 2>&1 | tee "$log"

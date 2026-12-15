#!/usr/bin/env bash
# Uses a separate, already provisioned environment and one assigned physical GPU.
set -euo pipefail
D=$(cd "$(dirname "$0")" && pwd -P)
source "$D/isolate.sh"
[[ "$D" == "$P"/releases/*/prod/deploy/server && "$1" =~ ^(4B|9B)$ && "${CUDA_VISIBLE_DEVICES:-}" =~ ^[0-3]$ ]]
export MUJOCO_EGL_DEVICE_ID="$CUDA_VISIBLE_DEVICES" TOKENIZERS_PARALLELISM=false
path="$P/models/Qwen3.5-$1"
venv="$P/envs/vlm-s9"
[[ "$(realpath -e "$path")" == "$path" && "$(realpath -e "$venv")" == "$venv" ]]
test -x "$venv/bin/python"
test -z "$(git -C "$D" status --porcelain)"
out=$(mktemp -d "$P/results/S9B-$1-XXXXXXXX")
printf '%s\n' "$out"
archive(){
  rc=$?
  echo "$rc" > "$out/exit-code"
  (cd "$out" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
}
trap archive EXIT
git -C "$D" rev-parse HEAD > "$out/commit"
cp "$D/qwen35.json" "$out/"
"$venv/bin/python" -Im pip list --format=json > "$out/packages.json"
for stage in step reload; do
  "$venv/bin/python" -Bu "$D/train_probe.py" "$1" "$path" cuda "$stage" "$out/adapter" 2>&1 | tee "$out/$stage.log"
done

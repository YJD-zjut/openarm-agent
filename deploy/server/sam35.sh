#!/bin/bash
set -eu
D=$(cd "$(dirname "$0")";pwd -P)
source "$D/isolate.sh"
cd "$1"
exec >>status 2>&1
trap 'echo $? >exit-code;find . -type f ! -name SHA256SUMS -print0|sort -z|xargs -0 sha256sum >SHA256SUMS' EXIT
git -C "$D" rev-parse HEAD
date -Is
while [[ ! -f $P/input/sam3-71ca477/READY ]];do sleep 30;done
(cd "$P/input/sam3-71ca477";sha256sum -c SHA256SUMS;echo '6d06f0a5f84e435071fe6603e61d0b4cc7b40e0d39d487cfd4d67d8cc11cc14a  model.safetensors' |sha256sum -c -)
exec 9>"$P/runtime/s9c-gpu0.lock"
flock 9
[[ -z $(nvidia-smi -i 0 --query-compute-apps=pid --format=csv,noheader) ]]
export CUDA_VISIBLE_DEVICES=0
for mode in infer score;do "$P/envs/vlm-s9/bin/python" -IBu "$D/sam35.py" "$P" "$mode";done
date -Is

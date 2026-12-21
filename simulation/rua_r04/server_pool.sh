#!/bin/bash
# Existing authorized host and model only. Launch inside dedicated detached tmux.
set -euo pipefail
umask 077
cd /data/vla/YJD_rua
id=${1:?}
[[ "$id" =~ ^R04M-SVC(03|04|05|06|07|08|09|10|11|12|13|14|15|16|17)G([0-3])(A)?$ ]] || exit 64
family=${BASH_REMATCH[1]}
gpu=${BASH_REMATCH[2]}
port=$((18440+gpu))
out="$PWD/experiments-lite/$id"
test ! -e "$out/start"
exec >>"$out/log" 2>&1
trap 'rc=$?; echo "$(date -Ins) $rc" > "$out/exit"' EXIT
exec 9>"runtime/s9c-gpu$gpu.lock"
flock -n 9 || { echo "GPU $gpu lock busy before startup"; exit 75; }
test "$(hostname -s)" = robot-04
# Refuse occupied GPUs, including jobs outside our lock convention.
free=$(nvidia-smi -i "$gpu" --query-gpu=memory.used --format=csv,noheader,nounits)
test "$free" -lt 100 || { echo "GPU $gpu still using $free MiB before startup"; exit 75; }
echo "$(date -Ins) launcher=$$ gpu=$gpu port=$port tmux=$TMUX" > "$out/start"
cat /proc/self/cgroup >> "$out/start"
sha256sum -c experiments-lite/EM-service-JR376yoz/versions
(cd "$out";sha256sum -c hashes)
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=$gpu MUJOCO_EGL_DEVICE_ID=$gpu HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
if [[ "$family" = 04 ]];then
  case "$gpu" in 0) export R04_PREFILL_CHUNK=0;;1) export R04_PREFILL_CHUNK=4096;;2) export R04_PREFILL_CHUNK=8192;;3) export R04_PREFILL_CHUNK=16384;;esac
fi
if [[ "$family" = 05 ]];then
  export R04_ATTN=sdpa
fi
if [[ "$family" = 06 || "$family" = 07 || "$family" = 08 || "$family" = 09 || "$family" = 10 ]];then
  export R04_ATTN=efficient
fi
if [[ "$family" = 08 || "$family" = 09 || "$family" = 10 ]];then
  if [[ "$gpu" -ge 2 ]];then export R04_THINKING=1;else export R04_THINKING=0;fi
fi
if [[ "$family" = 11 || "$family" = 12 || "$family" = 13 || "$family" = 14 || "$family" = 15 || "$family" = 16 || "$family" = 17 ]];then
  export R04_ATTN=efficient RUA_ARGUMENT_FEEDBACK=1 R04_THINKING=1
  if [[ "$gpu" = 3 || "$family" = 15 || "$family" = 16 || "$family" = 17 ]]; then export R04_THINKING=0; fi
fi
if [[ "$family" = 16 || "$family" = 17 ]]; then export R04_PROGRESS=1;fi
export RUA_VERIFIED_CONTEXT=262144 # legacy profile field, now native config bound; not memory certification
export RUA_FROZEN_NATIVE_WORKER=$PWD/releases/07111e1c84a89d8c476e521b29abf221ce0251cf/prod/deploy/server/native21.py
export PYTHONPATH=$PWD/tmp
nvidia-smi -i "$gpu" --query-gpu=name,memory.free,utilization.gpu --format=csv
envs/vlm-s9/bin/python tmp/inference_bridge.py --worker "$out/open_worker.py" --model models/Qwen3.5-4B --output "$out" --port "$port" &
pid=$!
echo "$pid" > "$out/pid"
wait "$pid"

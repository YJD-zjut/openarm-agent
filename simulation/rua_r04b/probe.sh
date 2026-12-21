#!/bin/bash
set -euo pipefail
umask 077
cd /data/vla/YJD_rua
d=$(dirname "$(realpath "$0")")
test ! -e "$d/start"
exec >>"$d/log" 2>&1
trap 'rc=$?; echo "$(date -Ins) $rc" > "$d/exit"' EXIT
exec 9>runtime/s9c-gpu2.lock
flock -n 9
test "$(hostname -s)" = robot-04
test "$(nvidia-smi -i 2 --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 100
echo "$(date -Ins) pid=$$ gpu=2 tmux=$TMUX" >"$d/start"
cat /proc/self/cgroup >>"$d/start"
sha256sum -c experiments-lite/EM-service-JR376yoz/versions
(cd "$d";sha256sum -c hashes)
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=2 MUJOCO_EGL_DEVICE_ID=2 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export R04_ATTN=efficient R04_THINKING=0 RUA_VERIFIED_CONTEXT=262144
export RUA_FROZEN_NATIVE_WORKER=$PWD/releases/07111e1c84a89d8c476e521b29abf221ce0251cf/prod/deploy/server/native21.py
export PYTHONPATH=$PWD/tmp
envs/vlm-s9/bin/python "$d/native_tiles.py" models/Qwen3.5-4B < "$d/input.jsonl" > "$d/output.jsonl"

#!/bin/bash
# Run inside detached tmux on authorized school host. One private job directory.
set -euo pipefail
umask 077
cd /data/vla/YJD_rua
id=${1:-R04M-SVC01}
case "$id" in
  R04M-SVC01) limit=16384 ;;
  R04M-SVC02) limit=32768 ;;
  R04M-SVC03) limit=262144 ;; # frozen 4B text_config, not a measured memory guarantee
  *) exit 64 ;;
esac
out="$PWD/experiments-lite/$id"
test ! -e "$out/start"
exec >>"$out/log" 2>&1
trap 'rc=$?; echo "$(date -Ins) $rc" > "$out/exit"' EXIT
exec 9>runtime/s9c-gpu0.lock
flock -n 9
test "$(hostname -s)" = robot-04
echo "$(date -Ins) launcher=$$ tmux=$TMUX" > "$out/start"
cat /proc/self/cgroup >> "$out/start"
sha256sum -c experiments-lite/EM-service-JR376yoz/versions
(cd "$out" && sha256sum -c hashes)
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 MUJOCO_EGL_DEVICE_ID=0 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export RUA_VERIFIED_CONTEXT=$limit RUA_FROZEN_NATIVE_WORKER=$PWD/releases/07111e1c84a89d8c476e521b29abf221ce0251cf/prod/deploy/server/native21.py
export PYTHONPATH=$PWD/tmp
nvidia-smi -i 0 --query-gpu=name,memory.free,utilization.gpu --format=csv
envs/vlm-s9/bin/python tmp/inference_bridge.py --worker "$out/open_worker.py" --model models/Qwen3.5-4B --output "$out" --port 18439 &
pid=$!
echo "$pid" > "$out/pid"
wait "$pid"

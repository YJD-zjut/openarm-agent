#!/bin/bash
set -euo pipefail
D=$(cd "$(dirname "$0")";pwd -P)
source "$D/isolate.sh"
rev=$(git -C "$D" rev-parse HEAD)
[[ $D == "$P/releases/$rev/prod/deploy/server" && -z $(git -C "$D" status --porcelain) ]]
root=$(realpath -e "$1")
[[ $root == "$P/results/N36-"???????? ]]
W=$P/releases/b0836c03ace87745a5d9142bfeba4fe4d8fe3027
A=$W/env/bin/python; B=$W/v10/benchmark/bin/python; V=$P/envs/vlm-s9/bin/python
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl LIBERO_CONFIG_PATH="$W/v10/lcfg" OPENARM_SIM_ROOT="$W"
export TOKENIZERS_PARALLELISM=false PYTORCH_CUDA_ALLOC_CONF=garbage_collection_threshold:0.60
unset A3_ADAPTER
acquire(){
 while true;do
  for g in "$@";do
   exec 9>"$P/runtime/s9c-gpu$g.lock"
   if flock -n 9;then
    busy=$(nvidia-smi -i "$g" --query-compute-apps=pid --format=csv,noheader)
    free=$(nvidia-smi -i "$g" --query-gpu=memory.free --format=csv,noheader,nounits)
    if [[ -z $busy && $free -ge 29000 ]];then
     export CUDA_VISIBLE_DEVICES="$g" MUJOCO_EGL_DEVICE_ID="$g"
     echo "$(date -Is) gpu $g"
     "$V" -B "$D/egl.py"
     return
    fi
   fi
   exec 9>&-
  done
  sleep 15
 done
}
export N36=$root D A B V W
export CUTOFF=$(date -d '2026-12-16T08:30:00+0800' +%s)
cd "$root"
case ${2:-supervise} in
supervise)
 exec >>night.log 2>&1
 exec 8>"$root/supervisor.lock"
 flock -n 8 || exit 2
 if [[ ! -e ready ]];then
  echo "$rev" >commit
  mkdir -p inputs jobs
  ln -sfn "$W/v10" v10
  cp "$D"/{ledger36.py,source36.sha256} .
  cp "$P/results/A34native-TsOZe8lC"/m*.npz inputs/
  echo "b0394e52d54bd82414db801d10a3b4a3b04277a672ad8a8b338c19b16f3e9e81  $P/results/A3-local-uJyLEKTG/adapter/adapter_model.safetensors"|sha256sum -c -
  "$V" -Bu "$D/fixtures36.py"
  for g in 0 1 2 3;do
    out="$root/g$g"
    mkdir -p "$out";ln -sfn "$W/v10" "$out/v10"
    bash "$D/stage21.sh" "$out"
    sim="$out/a21/simulation"
    cp "$D/egl.py" "$D/ledger36.py" "$sim/"
    sed -i '/^        env.reset()$/a\        from egl import check_display\n        check_display()' "$sim/panda11.py"
    sed -i 's/^ target={.*/ target=read(Path("job.json"))["target"]+"_1"/;s/obs.append(dict(step=i,/obs.append(dict(step=i,other_mm=max(float(np.linalg.norm(pos[n]-start[n])*1000) for n in pos if n!=target),/' "$sim/audit19d.py"
    for f in fixtures/*;do ln -sfn "$root/$f" "$sim/runs/cross14/${f##*/}";done
  done
  touch ready
 fi
 while (( $(date +%s)<CUTOFF ));do
    if python3 -Bu "$D/queue36.py";then break;fi
    sleep 20
 done
 ;;
job)
 g=$3;k=$4;arm=$5
 cd "$root/g$g/a21/simulation"
 cp "$root/jobs/$k/job.json" job.json
 export CUDA_VISIBLE_DEVICES="$g" MUJOCO_EGL_DEVICE_ID="$g"
 "$V" -Bu "$D/egl.py"
 if [[ $arm == local ]];then export A3_ADAPTER="$P/results/A3-local-uJyLEKTG/adapter";fi
 if [[ $k == F* ]];then
   "$A" -Bu "$D/physical36.py"
 else
   "$A" -Bu "$D/actor36.py" "$V|-Bu" "$P/models/Qwen3.5-4B" cuda "$k"
   "$A" -B check21.py QA "$k"
 fi
 "$B" -Bu audit19d.py "QA/$k" >"$root/jobs/$k/audit"
 ;;
esac

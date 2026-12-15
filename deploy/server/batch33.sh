#!/bin/bash
set -euo pipefail
D=$(cd "$(dirname "$0")";pwd -P)
source "$D/isolate.sh"
rev=$(git -C "$D" rev-parse HEAD)
[[ $D == "$P/releases/$rev/prod/deploy/server" && -z $(git -C "$D" status --porcelain) ]]
root=$(realpath -e "$1")
[[ $root == "$P/results/A33-"???????? ]]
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
cd "$root"
exec >> status 2>&1
seal(){
 rc=$?
 echo "$rc" >exit-code
 find . -type f ! -name SHA256SUMS -print0|sort -z|xargs -0 sha256sum >SHA256SUMS
}
trap seal EXIT
echo "$rev $(date -Is)"
(cd "$P/models/clipseg-a33";sha256sum -c "$D/weights33.sha256")
acquire 0 1 2 3
parent=$P/results/A33-2BhgqaXG
(cd "$parent";sha256sum --quiet -c SHA256SUMS)
cp "$parent"/{rows.json,*.npz} .
for mode in oracle score;do
 py=$A
 if [[ $mode == infer ]];then py=$V;fi
 if [[ $mode == oracle ]];then py=$B;fi
 echo "$mode $(date -Is)"
 "$py" -Bu "$D/audit33.py" "$mode" "$P"
done
date -Is

#!/bin/bash
set -euo pipefail
D=$(cd "$(dirname "$0")";pwd -P)
source "$D/isolate.sh"
rev=$(git -C "$D" rev-parse HEAD)
[[ $D == "$P/releases/$rev/prod/deploy/server" && -z $(git -C "$D" status --porcelain) ]]
root=$(realpath -e "$1")
[[ $root == "$P/results/A31-"???????? ]]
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
stage(){
 mkdir "$1";ln -s "$W/v10" "$1/v10"
 bash "$D/stage21.sh" "$1"
 cd "$1/a21/simulation"
 cp "$D/egl.py" .
 sed -i '/^        env.reset()$/a\        from egl import check_display\n        check_display()' panda11.py
 grep -q '^        check_display()' panda11.py
}
keys=(P72 J73 J74 P75)
case ${2:?} in
prepare)
 echo "$rev" > "$root/commit"
 sha256sum -c "$D/fixtures21.sha256" --quiet
 for bin in "$A" "$B" "$V";do "$bin" -Im pip list --format=json;done >"$root/env.txt"
 cp "$D/qwen35.json" "$root/"
 stage "$root/setup"
 (cd ../..; "$V" -B "$D/extract31.py")
 cp "$D/reset31.py" .
 acquire 3 2 1 0
 "$B" -Bu reset31.py
 python3 -c 'import json,sys;assert all(json.load(open("runs/cross14/20"+k[1:]+"/source.json"))["valid"] for k in sys.argv[1:])' "${keys[@]}"
 ;;
base|local)
 arm=$2;rep=$3;out=$root/$arm$rep
 [[ $rep == 1 || $rep == 2 ]]
 stage "$out"
 cp -r "$root/setup/a21/simulation/runs/cross14"/207[2-5] runs/cross14/
 echo "$arm" > "$out/arm";echo "$rev" > "$out/commit"
 export A31_REPLAY=$rep
 if [[ $arm == local ]];then
  export A3_ADAPTER="$P/results/A3-local-uJyLEKTG/adapter"
  echo "b0394e52d54bd82414db801d10a3b4a3b04277a672ad8a8b338c19b16f3e9e81  $A3_ADAPTER/adapter_model.safetensors" | sha256sum -c -
  acquire 3 2 1 0
 else
  acquire 0 1 2 3
 fi
 rc=0
 "$A" -Bu "$D/actor31.py" "$V|-Bu" "$P/models/Qwen3.5-4B" cuda "${keys[@]}" || rc=$?
 for k in "${keys[@]}";do
  if [[ ! -s runs/QA18f/$k/run.json ]];then rc=1;continue;fi
  "$A" -B check21.py QA "$k"
  "$B" -B audit19d.py "QA/$k" >"../$k.audit"
  (cd ..;"$A" -B "$D/resultA3.py" "$k") >>"$out/outcomes.jsonl"
 done
 exit "$rc"
 ;;
*) exit 2;;
esac

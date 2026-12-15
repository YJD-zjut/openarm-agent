#!/bin/bash
set -euo pipefail
D=$(cd "$(dirname "$0")";pwd -P);cd "$D";source ./isolate.sh
root=$(realpath -e "$1");old="$P/results/A31-Y5DKdA1D"
[[ $root == "$P/results/A32-"???????? ]]
exec >>"$root/status" 2>&1
seal(){
 rc=$?;echo "$rc" > "$root/exit-code";echo "$(date -Is) exit $rc"
 (cd "$root";find . -type f ! -name SHA256SUMS -print0|sort -z|xargs -0 sha256sum >SHA256SUMS)
}
trap seal EXIT
git rev-parse HEAD > "$root/commit"
test -z "$(git status --porcelain)"
(cd "$old";sha256sum --quiet -c SHA256SUMS)
W=$P/releases/b0836c03ace87745a5d9142bfeba4fe4d8fe3027
A=$W/env/bin/python;B=$W/v10/benchmark/bin/python;V=$P/envs/vlm-s9/bin/python
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl LIBERO_CONFIG_PATH="$W/v10/lcfg" OPENARM_SIM_ROOT="$W"
export TOKENIZERS_PARALLELISM=false PYTORCH_CUDA_ALLOC_CONF=garbage_collection_threshold:0.60
unset A3_ADAPTER
acquire(){
 while true;do
  for g in "$@";do
   exec 9>"$P/runtime/s9c-gpu$g.lock"
   if flock -n 9;then
    busy=$(nvidia-smi -i "$g" --query-compute-apps=pid --format=csv,noheader)
    if [[ -z $busy ]];then
     export CUDA_VISIBLE_DEVICES="$g" MUJOCO_EGL_DEVICE_ID="$g"
     echo "$(date -Is) gpu $g"
     "$V" -B "$D/egl.py";return
    fi
   fi
   exec 9>&-
  done
  sleep 10
 done
}
arms=(base1 base2 local1 local2)
stage(){
 cd "$D";out=$root/$1;mkdir "$out";ln -s "$W/v10" "$out/v10"
 bash "$D/stage21.sh" "$out"
 cd "$out/a21/simulation"
 cp -r "$old/setup/a21/simulation/runs/cross14/2073" runs/cross14/
 cp "$D"/{egl,place32,geom32}.py .
 sed -i '/^        env.reset()$/a\        from egl import check_display\n        check_display()' panda11.py
 cmp panda11.py "$old/base1/a21/simulation/panda11.py"
}
original(){
 acquire 2 1 0 3
 stage original
 for a in "${arms[@]}";do
  r="$old/$a/a21/simulation/runs"
  id=$(python3 -c 'import sys,json;print(json.load(open(sys.argv[1]))["run"])' "$r/QA18f/J73/run.json")
  "$B" -B geom32.py "$r/$id" runs/cross14/2073 > "$root/$a.geom"
 done
}
matrix(){
 cd "$D"
 for i in 0 1 2 3;do
  for j in "$i" 0 1 2 3;do
   [[ ! -e $root/c$i$j ]] || continue
   echo "$(date -Is) c$i$j"
   stage c$i$j
   "$A" -Bu place32.py "$old" "$i" "$j"
   "$B" -B audit19d.py QA/J73 > ../J73.audit
   id=$(python3 -c 'import json;print(json.load(open("runs/QA18f/J73/run.json"))["run"])')
   "$B" -B geom32.py "runs/$id" runs/cross14/2073 > ../J73.geom
   (cd ..;"$A" -B -c 'from pathlib import Path;import json,sys;sys.path.insert(0,"simulation");from index20a2 import audit;print(json.dumps(audit(Path("J73.audit"))))' > outcome.json)
  done
 done
}
probe(){
 if [[ $1 == local ]];then
  export A3_ADAPTER="$P/results/A3-local-uJyLEKTG/adapter"
  echo "b0394e52d54bd82414db801d10a3b4a3b04277a672ad8a8b338c19b16f3e9e81  $A3_ADAPTER/adapter_model.safetensors"|sha256sum -c -
  acquire 3 1 2 0
 else acquire 0 1 2 3;fi
 mkdir "$root/$1"
 /usr/bin/time -v -o "$root/$1.cost" "$V" -Bu id32.py "$old" "$P/models/Qwen3.5-4B" "$root/$1" "$1"1 "$1"2
}
echo "$(date -Is) begin"
if [[ ${2:-all} == all ]];then
 (probe base) >"$root/base.log" 2>&1 & b=$!
 (probe local) >"$root/local.log" 2>&1 & l=$!
fi
rc=0
if [[ ${2:-all} != id ]];then
 (set -e;original;matrix) >"$root/physical.log" 2>&1 & m=$!
 wait "$m" || rc=1
fi
if [[ ${2:-all} == all ]];then wait "$b" || rc=1;wait "$l" || rc=1;fi
exit "$rc"

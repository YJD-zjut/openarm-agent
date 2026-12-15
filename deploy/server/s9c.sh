#!/bin/bash
set -euo pipefail
D=$(cd "$(dirname "$0")" && pwd -P)
source "$D/isolate.sh"
mode=${1:?image|train|tool|agent|batch}
[[ $mode =~ ^(image|train|tool|agent|batch)$ && ${CUDA_VISIBLE_DEVICES:-} == 3 ]]
export MUJOCO_EGL_DEVICE_ID=3 TOKENIZERS_PARALLELISM=false
rev=$(git -C "$D" rev-parse HEAD)
[[ $D == "$P/releases/$rev/prod/deploy/server" && -z $(git -C "$D" status --porcelain) ]]
exec 9>"$P/runtime/s9c-gpu3.lock"
flock -n 9
nvidia-smi -i 3 --query-gpu=index,name,uuid,memory.free --format=csv
busy=$(nvidia-smi -i 3 --query-compute-apps=pid --format=csv,noheader)
[[ -z "$busy" ]] || { echo "GPU3 busy";exit 1; }
V=$P/envs/vlm-s9; M=$P/models/Qwen3.5-4B
[[ $(realpath -e "$V") == "$V" && $(realpath -e "$M") == "$M" ]]
cd "$D"
sha256sum -c fixtures21.sha256 --quiet
if [[ $mode == train ]];then exec bash "$D/s9_train.sh" 4B;fi
out=$(mktemp -d "$P/results/S9C-$mode-XXXXXXXX")
echo "$out"
archive(){
 rc=$?
 echo "$rc" > "$out/exit-code"
 (cd "$out" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS)
}
trap archive EXIT
echo "$rev" >"$out/commit"
cp qwen35.json fixtures21.sha256 "$out/"
"$V/bin/python" -Im pip list --format=json >"$out/packages.json"
exec >"$out/run.log" 2>&1
"$V/bin/python" -B egl.py
case "$mode" in
 image) "$V/bin/python" -Bu s9.py 4B "$M" smoke;;
 tool)
 "$V/bin/python" -B tool21.py make >"$out/probe.jsonl"
 "$V/bin/python" -Bu native21.py "$M" cuda <"$out/probe.jsonl" >"$out/responses.jsonl"
 "$V/bin/python" -B tool21.py check "$out/responses.jsonl";;
 agent|batch)
 W=$P/releases/b0836c03ace87745a5d9142bfeba4fe4d8fe3027
 [[ $(realpath -e "$W") == "$W" ]]
 A=$W/env; B=$W/v10/benchmark
 test -x "$A/bin/python"; test -x "$B/bin/python"
 export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl LIBERO_CONFIG_PATH="$W/v10/lcfg" OPENARM_SIM_ROOT="$W"
 test -s "$LIBERO_CONFIG_PATH/config.yaml"
 "$A/bin/python" -Im pip list --format=json >"$out/actor-env.json"
 "$B/bin/python" -Im pip list --format=json >"$out/physics-env.json"
 ln -s "$W/v10" "$out/v10"
 bash "$D/stage21.sh" "$out"
 cd "$out/a21/simulation"
 cp "$D/egl.py" .
 sed -i '/^        env.reset()$/a\        from egl import check_display\n        check_display()' panda11.py
 grep -q '^        check_display()' panda11.py
 keys=(P33)
 if [[ $mode == batch ]];then keys=(J32 P31 J34 P35 J36);fi
 rc=0
 "$A/bin/python" -Bu "$D/actor21.py" "$V/bin/python|-Bu" "$M" cuda "${keys[@]}" || rc=$?
 for k in "${keys[@]}";do
   if [[ ! -s runs/QA18f/$k/run.json ]];then rc=1;continue;fi
   "$A/bin/python" -B check21.py QA "$k"
   "$B/bin/python" -B audit19d.py "QA/$k" >"../$k.audit"
   (cd .. && "$A/bin/python" -B "$D/result21.py" "$k") >>"$out/outcomes.jsonl"
 done
 exit "$rc";;
esac

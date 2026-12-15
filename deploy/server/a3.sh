#!/bin/bash
set -euo pipefail
D=$(cd "$(dirname "$0")" && pwd -P)
source "$D/isolate.sh"
mode=${1:?collect|base|local|success}
card=${CUDA_VISIBLE_DEVICES:-}
[[ $card =~ ^[0-3]$ && $mode == base ]]
unset A3_ADAPTER
export MUJOCO_EGL_DEVICE_ID="$card" TOKENIZERS_PARALLELISM=false
rev=$(git -C "$D" rev-parse HEAD)
[[ $D == "$P/releases/$rev/prod/deploy/server" && -z $(git -C "$D" status --porcelain) ]]
exec 9>"$P/runtime/s9c-gpu$card.lock"
flock -n 9
nvidia-smi -i "$card" --query-gpu=index,name,uuid,memory.free --format=csv
busy=$(nvidia-smi -i "$card" --query-compute-apps=pid --format=csv,noheader)
if [[ -n "$busy" ]]; then
  free=$(nvidia-smi -i "$card" --query-gpu=memory.free --format=csv,noheader,nounits)
  [[ ${A3_SHARED_BASE:-0} == 1 && $free =~ ^[0-9]+$ && $free -ge 23040 ]] || { echo "GPU busy";exit 1; }
  echo "Shared Base GPU $card: $free MiB free; timing is contended"
fi
export PYTORCH_CUDA_ALLOC_CONF=garbage_collection_threshold:0.60
V=$P/envs/vlm-s9; M=$P/models/Qwen3.5-4B
[[ $(realpath -e "$V") == "$V" && $(realpath -e "$M") == "$M" ]]
cd "$D"
sha256sum -c fixtures21.sha256 --quiet
sha256sum -c fixturesA3.sha256 --quiet
out=$(mktemp -d "$P/results/A3-$mode-XXXXXXXX")
echo "$out"
archive(){
 rc=$?
 echo "$rc" > "$out/exit-code"
 (cd "$out" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS)
}
trap archive EXIT
echo "$rev" >"$out/commit"
cp qwen35.json fixtures21.sha256 fixturesA3.sha256 "$out/"
"$V/bin/python" -Im pip list --format=json >"$out/packages.json"
exec >"$out/run.log" 2>&1
"$V/bin/python" -B egl.py
echo "$mode" >"$out/arm"
letters=ABCDEFGHIJKLMNOPQRSTUVWXYZ
phase=eval
if [[ $mode == collect ]];then phase=collect; fi
if [[ $mode == local || $mode == success ]]; then
 src=$(realpath -e "${2:?collection path}")
 [[ $src == "$P/results/A3-collect-"???????? && $(cat "$src/commit") == "$rev" && $(cat "$src/exit-code") == 0 && $(cat "$src/arm") == collect ]]
 (cd "$src"; sha256sum -c SHA256SUMS --quiet)
 echo "$src" >"$out/source"
 "$V/bin/python" -Bu "$D/a3fit.py" "$M" "$src" "$mode" "$out"
 export A3_ADAPTER="$out/adapter"
fi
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
 cp -r "$D/fixturesA3"/. runs/cross14/
 sed -i '/^        env.reset()$/a\        from egl import check_display\n        check_display()' panda11.py
 grep -q '^        check_display()' panda11.py
 read -ra keys <<< "$("$A/bin/python" -B "$D/a3split.py" "$phase")"
 [[ ${#keys[@]} == 16 ]]
 prev=$(realpath -e "${A3_PREVIOUS:?sealed interrupted Base required}")
 [[ $prev == "$P/results/A3-base-"???????? && $(cat "$prev/arm") == base && $(cat "$prev/exit-code") != 0 ]]
 old=$(cat "$prev/commit")
 [[ $old =~ ^[0-9a-f]{40}$ ]]
 git -C "$D" diff --quiet "$old" HEAD -- ../../simulation ../../src ../../external ../../config ../../assets ../../integrations . ':(exclude)a3.sh'
 (cd "$prev";sha256sum -c SHA256SUMS --quiet)
 printf '%s\n' "$prev" > "$out/previous"
 cmp "$prev/packages.json" "$out/packages.json"
 cmp "$prev/physics-env.json" "$out/physics-env.json"
 cmp "$prev/actor-env.json" "$out/actor-env.json"
 n=0
 for k in "${keys[@]}";do
   slot="$prev/a21/simulation/runs/QA18f/$k"
   [[ -d $slot ]] || break
   id=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["run"])' "$slot/run.json")
   [[ $id =~ ^[0-9a-f]{32}$ ]]
   test -s "$prev/a21/simulation/runs/$id/events.json"
   mkdir -p runs/QA18f
   cp -a "$slot" runs/QA18f/
   cp -a "$prev/a21/simulation/runs/$id" runs/
   n=$((n+1))
 done
 [[ $n -gt 0 && $n -lt 16 && $(find "$prev/a21/simulation/runs/QA18f" -mindepth 1 -maxdepth 1 -type d|wc -l) == "$n" ]]
 echo "Sealed prefix $n including interruptions. No resampling."
 rc=0
 "$A/bin/python" -Bu "$D/actorA3.py" "$V/bin/python|-Bu" "$M" cuda "${keys[@]:n}" || rc=$?
 for k in "${keys[@]}";do
   if [[ ! -s runs/QA18f/$k/run.json ]];then rc=1;continue;fi
   "$A/bin/python" -B check21.py QA "$k"
   "$B/bin/python" -B audit19d.py "QA/$k" >"../$k.audit"
   (cd .. && "$A/bin/python" -B "$D/resultA3.py" "$k") >>"$out/outcomes.jsonl"
 done
 [[ $rc == 0 ]] || exit "$rc"
 cd ..
 "$A/bin/python" -B "$D/a3data.py" "$phase" >"$out/labels.json"
 if [[ $mode == collect ]];then
  cd simulation
  for k in "${keys[@]}";do
   "$A/bin/python" -B branchA3.py "$k" >"../$k.ranks"
   while read -r j; do
    "$A/bin/python" -B branchA3.py "$k" "$j"
    tag=$(printf "X%s" "${letters:j:1}")
    "$B/bin/python" -B audit19d.py "$tag/$k" >"../$tag$k.audit"
   done <"../$k.ranks"
  done
  cd ..
  "$A/bin/python" -B "$D/a3contrast.py" >"$out/contrast.json"
 fi

#!/bin/bash
set -eu
cd "$(dirname "$0")"
src=$PWD
ws=$(realpath ../../..)
d=$(realpath -m "$1")
mkdir "$d"
mkdir -p "$d/v19e/simulation/runs"
for x in env v10;do ln -s "$ws/$x" "$d/$x";done
for x in docs integrations src config external assets;do ln -s "$src/../$x" "$d/v19e/$x";done
cd "$d/v19e/simulation"
export LIBERO_CONFIG_PATH="$ws/v10/lcfg" OPENARM_SIM_ROOT="$d" PYTHONPATH="$ws/v10/lib" MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1
ln -s "$ws/e2/v19e/simulation/runs/DD18f" runs/
for x in cross14 QA18f FF18f; do ln -s "$ws/e2/simulation/runs/$x" runs/; done
for f in runs/{QA,FF}18f/P{7,8}/run.json runs/DD18f/P8/run.json;do
 id=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["run"])' "$f")
 base="$ws/e2/simulation/runs"; if [[ "$f" == runs/DD* ]];then base="$ws/e2/v19e/simulation/runs"; fi
 ln -s "$base/$id" runs/
done
cp "$src"/*.py .
sed -i 's/count >= 230/count >= 400/;s/count + 6 > 230/count + 6 > 400/' panda11.py
sed -i 's/len(t)<=230/len(t)<=400/' audit19d.py
sed -i 's/if np.linalg.norm(end-start)/if self.ops < 2 or np.linalg.norm(end-start)/' via19e.py
python3 -B via19e.py
python3 -B setup20.py
for trial in "${@:2}"; do
case "$trial" in U) rank=0;; V) rank=1;; W) rank=2;; *) exit 2;; esac
for spec in 'UA P7 first full' 'UB P7 first center' 'UC P8 first full' 'UD P8 first center' 'UE P8 retry full' 'UF P8 retry center'; do
 read -r mode key phase variant <<< "$spec"
 mode="$trial${mode:1}"
 ../../env/bin/python -B branch20.py "$mode" "$key" "$phase" "$variant" "$rank" >"../$mode.log" 2>&1
 "$ws/v10/benchmark/bin/python" -B audit19d.py "$mode/$key" >"../$mode.audit" 2>>"../$mode.log"
done
python3 -B score19e.py ../"$trial"{E,F}.audit >../"$trial"-scores.jsonl
done

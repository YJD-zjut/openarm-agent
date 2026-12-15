#!/bin/bash
set -eu
cd "$(dirname "$0")"
ws=$(realpath ../../..)
out=$(realpath "$1")
export LIBERO_CONFIG_PATH="$ws/v10/lcfg" PYTHONPATH="$PWD" MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1
for d in 0 20 60 120;do
 "$ws/v10/benchmark/bin/python" -B delay20.py "$ws/e2/simulation/runs" "$out" "$d" > "$out/$d.log" 2>&1
 grep '^RESULT' "$out/$d.log"
done

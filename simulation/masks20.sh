#!/bin/bash
set -eu
cd "$(dirname "$0")"
ws=$(realpath ../../..)
export OPENARM_SIM_ROOT="$ws" MUJOCO_GL=egl PYTHONPATH="$ws/v10/lib:$PWD/../src:$PWD/../integrations/codex_openarm_mcp/src" OPENBLAS_NUM_THREADS=1
"$ws/env/bin/python" -B masks20.py "$ws"

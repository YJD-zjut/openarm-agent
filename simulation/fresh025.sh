set -euo pipefail
cd "$(dirname "$0")"
export OPENARM_SIM_ROOT=$(realpath ../..) LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg) MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1
B=../../v10/benchmark/bin/python
A=../../../env/bin/python
"$B" -B validate025.py gen
PYTHONPATH=../../v10/lib "$A" -B validate025.py pred
sha256sum runs/locked.json >../../fresh.sha
bash d025.sh act 2600 2615
"$B" -B validate025.py score
sha256sum -c ../../fresh.sha
PYTHONPATH=../../v10/lib "$A" -B validate025.py ev >../../confirmation

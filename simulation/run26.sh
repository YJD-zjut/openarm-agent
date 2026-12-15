set -euo pipefail
cd "$(dirname "$0")"
export OPENARM_SIM_ROOT=$(realpath ../..) LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg) MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1
mkdir -p runs/cross14
B=../../v10/benchmark/bin/python
A=../../../env/bin/python
case "$1" in
gen) "$B" -B push26.py "$@";;
score) "$B" -B score26.py "$2";;
*) PYTHONPATH=../../v10/lib "$A" -B push26.py "$@";;
esac

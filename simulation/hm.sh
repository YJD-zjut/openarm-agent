set -eu
cd "$(dirname "$0")"
export OPENARM_SIM_ROOT=$(realpath ../..) LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg) MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1
if [ "$1" = score ];then shift;exec ../../v10/benchmark/bin/python -B scorehm.py "$@";fi
PYTHONPATH=../../v10/lib exec ../../../env/bin/python -B "$@"

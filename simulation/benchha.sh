set -eu
export OPENARM_SIM_ROOT=$(realpath ../..) LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg) MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1
PYTHONPATH=../../v10/torchlib exec ../../v10/benchmark/bin/python "$@"

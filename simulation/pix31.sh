set -eu
export OPENARM_SIM_ROOT=$(realpath ../..) LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg) MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1
../../v10/benchmark/bin/python -B pixels31.py >../../pixels.log 2>../../pixels.err

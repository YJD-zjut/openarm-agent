set -eu
export OPENARM_SIM_ROOT=$(realpath ../..) LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg) MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1
../../v10/benchmark/bin/python -B eval31.py {GA,GB,GC,GD}/{P7,J7,P8,J8} >../../eval.log 2>../../eval.err

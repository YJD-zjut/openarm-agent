set -eu
export OPENARM_SIM_ROOT=$(realpath ../..) LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg) MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1
../../v10/benchmark/bin/python -B eval31.py {RB,RD}/{P7,J7,P8,J8} >../../extra.log 2>../../extra.err

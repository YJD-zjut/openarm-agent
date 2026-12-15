export LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg) PYTHONPATH=$PWD:$(realpath ../../v10/torchlib) MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1
../../v10/benchmark/bin/python -B "$@"

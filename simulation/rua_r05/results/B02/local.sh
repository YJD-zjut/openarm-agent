set -eu
p=$(realpath ../../../v19a)
export HF_HUB_OFFLINE=1 HF_HOME="$p/hf-local" CUDA_VISIBLE_DEVICES="" PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=".:../src:../deploy/monitor:../../../s9c/deploy/server:$p/extras:$p/deps:$p/http:$p/vision:$(realpath ../../../v18p/lib):$(realpath ../../../v10/torchlib)"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6
exec ../../../v10/benchmark/bin/python -Bu "$@"

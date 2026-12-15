set -euo pipefail
cd "$(dirname "$0")"
export OPENARM_SIM_ROOT=$(realpath ../..) LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg) MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1
B=../../v10/benchmark/bin/python
A=../../../env/bin/python
mkdir -p runs/cross14
case "$1" in
 gen|score) "$B" -B physical27.py "$@";;
 act) seq "$2" "$3"| xargs -P2 -n1 env PYTHONPATH="$(realpath ../../v10/lib)" "$A" -B physical27.py run;;
 *) PYTHONPATH="$(realpath ../../v10/lib)" "$A" -B score27.py "$@";;
esac

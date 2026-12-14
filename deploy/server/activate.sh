# source ./activate.sh openarm|libero|train
export D="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
source "$D/isolate.sh" || return 1
export REV="$(git -C "$D" rev-parse HEAD)"
export W="$P/releases/$REV"
[[ "$D" == "$W/prod/deploy/server" && $(realpath "$T") == "$T" ]] || return 1
export A="$W/env" B="$W/v10/benchmark" LIBERO_CONFIG_PATH="$W/v10/lcfg" OPENARM_SIM_ROOT="$W"
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl
case "${1:-openarm}" in
 openarm) export VIRTUAL_ENV="$A";;
 libero) export VIRTUAL_ENV="$B";;
 train) unset VIRTUAL_ENV; export PATH="$T/bin:$PATH"; return 0;;
 *) return 2;;
esac
export PATH="$VIRTUAL_ENV/bin:$PATH"

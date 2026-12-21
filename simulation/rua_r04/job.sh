#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export OPENARM_SIM_ROOT="$HOME/evorua-sim-runtime" MUJOCO_GL=egl PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export PYTHONPATH="$PWD:$PWD/..:$PWD/../src:$PWD/../integrations/codex_openarm_mcp/src"
export PATH="$OPENARM_SIM_ROOT/env/bin:$PATH"
id=${1:?};shift
[[ "$id" =~ ^R04M-[A-Z0-9-]+$ ]]
dir="$OPENARM_SIM_ROOT/R04M-jobs/$id"
unit="evorua-$id"
export R04_OUTPUT="$dir"
if [[ $1 == _run ]];then
  shift
  test -n "$INVOCATION_ID" && test ! -e "$dir/start" || exit 64
  exec >>"$dir/log" 2>&1
  trap 'rc=$?; echo "$(date -Ins) $rc" >"$dir/exit"' EXIT
  echo "$(date -Ins) pid=$$" >"$dir/start"
  cat /proc/self/cgroup >>"$dir/start"
  test "$(git rev-parse HEAD)" = "$1";shift
  if [[ "$1" = tunnel ]];then
    ssh -NT -o BatchMode=yes -o ExitOnForwardFailure=yes -o RemoteCommand=none -o ServerAliveInterval=30 -L 127.0.0.1:18439:127.0.0.1:18439 evorua
  elif [[ "$1" = pair12 ]];then
    ssh -NT -o BatchMode=yes -o ExitOnForwardFailure=yes -o RemoteCommand=none -o ServerAliveInterval=30 -L 127.0.0.1:18540:127.0.0.1:18440 -L 127.0.0.1:18541:127.0.0.1:18441 evorua
  elif [[ "$1" = dual17 ]];then
    ssh -NT -o BatchMode=yes -o ExitOnForwardFailure=yes -o RemoteCommand=none -o ServerAliveInterval=30 -L 127.0.0.1:18940:127.0.0.1:18440 -L 127.0.0.1:18942:127.0.0.1:18442 evorua
  elif [[ "$1" = dual16 ]];then
    ssh -NT -o BatchMode=yes -o ExitOnForwardFailure=yes -o RemoteCommand=none -o ServerAliveInterval=30 -L 127.0.0.1:18840:127.0.0.1:18440 -L 127.0.0.1:18842:127.0.0.1:18442 evorua
  elif [[ "$1" = trio15 ]];then
    ssh -NT -o BatchMode=yes -o ExitOnForwardFailure=yes -o RemoteCommand=none -o ServerAliveInterval=30 -L 127.0.0.1:18740:127.0.0.1:18440 -L 127.0.0.1:18742:127.0.0.1:18442 -L 127.0.0.1:18743:127.0.0.1:18443 evorua
  elif [[ "$1" = pair14 ]];then
    ssh -NT -o BatchMode=yes -o ExitOnForwardFailure=yes -o RemoteCommand=none -o ServerAliveInterval=30 -L 127.0.0.1:18642:127.0.0.1:18442 -L 127.0.0.1:18643:127.0.0.1:18443 evorua
  elif [[ "$1" = tunnel4 ]];then
    ssh -NT -o BatchMode=yes -o ExitOnForwardFailure=yes -o RemoteCommand=none -o ServerAliveInterval=30         -L 127.0.0.1:18440:127.0.0.1:18440 -L 127.0.0.1:18441:127.0.0.1:18441         -L 127.0.0.1:18442:127.0.0.1:18442 -L 127.0.0.1:18443:127.0.0.1:18443 evorua
  else
    lock="$OPENARM_SIM_ROOT/G2M-jobs/openarm.lock"
    if [[ "$1" = isolated ]];then
      shift
      lock="$dir/instance.lock"
    fi
    exec 9>"$lock";flock -n 9
    python "$@"
  fi
else
  rev=$(git rev-parse HEAD)
  test -z "$(git status --porcelain -- . ../deploy/monitor ../src ../integrations)"
  mkdir -p "$(dirname "$dir")";mkdir "$dir"
  printf '%s %s %s %s %s\n' "$(date -Ins)" "$rev" "$PWD" "$unit" "$*" >"$dir/request"
  systemd-run --user --unit="$unit" --property=Restart=no --working-directory="$PWD" /bin/bash "$PWD/rua_r04/job.sh" "$id" _run "$rev" "$@"
fi

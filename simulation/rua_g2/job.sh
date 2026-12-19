#!/usr/bin/env bash
# Monitor adaptation of Scientist r03g2_job.sh c9a5a91, local OpenArm only.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
base=$PWD
export OPENARM_SIM_ROOT="$HOME/evorua-sim-runtime"
export MUJOCO_GL=egl PYTHONUNBUFFERED=1
export PYTHONPATH="$base:$base/..:$base/../src:$base/../integrations/codex_openarm_mcp/src"
py="$OPENARM_SIM_ROOT/env/bin/python"
export PATH="$OPENARM_SIM_ROOT/env/bin:$PATH"
root="$OPENARM_SIM_ROOT/G2M-jobs"
id=${1:?unique run id}; op=${2:-status}
[[ $id =~ ^[a-zA-Z0-9_-]+$ ]] || exit 64
dir="$root/$id"
unit="evorua-monitor-$id.service"
case "$op" in
 status)
    systemctl --user show "$unit" -p ActiveState -p SubState -p Result -p MainPID -p ControlGroup || :
    cat "$dir"/{request,start,exit} 2>/dev/null || :
    tail -5 "$dir/log" 2>/dev/null || :
    exit 0 ;;
 _worker)
    [[ -n ${INVOCATION_ID:-} && ! -e "$dir/start" ]] || exit 64
    exec >>"$dir/log" 2>&1
    trap 'code=$?; printf "%s exit=%d\n" "$(date -Ins)" "$code" >"$dir/end.tmp"; mv "$dir/end.tmp" "$dir/exit"' EXIT
    exec 9>"$root/openarm.lock"
    flock -n 9 || exit 73
    printf '%s pid=%s unit=%s\n' "$(date -Ins)" "$$" "$unit" > "$dir/start"
    cat /proc/self/cgroup >> "$dir/start"
    [[ $(git rev-parse HEAD) = "$3" ]] || exit 65
    case "$4" in
       path) "$py" -m rua_g2.path_review runs/df7a878c10fe42ccba07b8dc934172a3 runs/d5396aa462aa4563b2530b904bf1f4a5 ;;
       extra) cd "/tmp/g-$5/simulation"; export PYTHONDONTWRITEBYTECODE=1 EVORUA_VERIFY_PYTHON="$py" PYTHONPATH="$PWD:$PWD/..:$PWD/../src:$PWD/../deploy/monitor:$PWD/../integrations/codex_openarm_mcp/src:$PWD/rua_g2"; "$py" "$base/rua_g2/close_review.py" extra;;
       close) cd "/tmp/g-$5/simulation"; export PYTHONDONTWRITEBYTECODE=1 EVORUA_VERIFY_PYTHON="$py" PYTHONPATH="$PWD:$PWD/..:$PWD/../src:$PWD/../deploy/monitor:$PWD/../integrations/codex_openarm_mcp/src:$PWD/rua_g2"; "$py" "$base/rua_g2/close_review.py";;
       fk) cd "/tmp/g-$5/simulation"; export PYTHONDONTWRITEBYTECODE=1 EVORUA_VERIFY_PYTHON="${EVORUA_FK_PYTHON:-$root/closemj327/fk/bin/python}" EVORUA_RAW_ROOT="$dir/raw" PYTHONPATH=.:..:../src:../deploy/monitor:../integrations/codex_openarm_mcp/src:rua_g2; "$EVORUA_VERIFY_PYTHON" r03g2_close_assets.py restore "$EVORUA_RAW_ROOT"; "$EVORUA_VERIFY_PYTHON" -m unittest r03g2_close_test; bash r03g2_verify.sh; "$EVORUA_VERIFY_PYTHON" "$base/rua_g2/close_fk.py";;
       suite) cd "/tmp/g-$5/simulation"; export PYTHONDONTWRITEBYTECODE=1 EVORUA_VERIFY_PYTHON="$py"; bash r03g2_verify.sh || { rc=$?; PYTHONPATH=.:..:../src:../deploy/monitor:../integrations/codex_openarm_mcp/src:rua_g2 "$py" rua_g2/transfers.py; exit "$rc"; };;
       clocks) cd "/tmp/g-$5/simulation"; export PYTHONPATH="$PWD:$PYTHONPATH" PYTHONDONTWRITEBYTECODE=1; "$py" "$base/rua_g2/boundaries.py"; "$py" "$base/rua_g/live.py" G2S11 G2S12 ;;
       peer) bash rua_g2/check_peer.sh "/tmp/g-$5/simulation" G2S02 G2S03 G2S04 G2S05 G2S06 G2S09 ;;
       check) "$py" -c 'import time,os;print(os.getpid());time.sleep(6);print("independent process finished")' ;;
       test) "$py" -m unittest -v rua_g2.test_service rua_g2.test_bridge rua_g2.test_load rua_g.test_open rua_g.test_guards rua_g.test_region rua_f.test_contract ;;
       witness) "$py" -m rua_g2.witness "$5" ;;
       *) exit 64 ;;
    esac
    exit 0 ;;
 clocks|peer|close|extra|suite|fk) [[ $# == 3 && $3 =~ ^[0-9a-f]{7}$ ]] || exit 64 ;;
 path|check|test) [[ $# == 2 ]] || exit 64 ;;
 witness) [[ $# == 3 && $3 =~ ^(identity|pose|direct|composite|independent|curved|tight|no_top|refined)$ ]] || exit 64 ;;
 *) exit 64 ;;
esac
[[ -x $py ]] || exit 69
rev=$(git rev-parse HEAD)
if [[ $op != check && -n $(git status --porcelain --untracked-files=normal -- . ../src ../integrations ../deploy/monitor) ]]; then
    echo 'freeze trial code before submitting' >&2; exit 65
fi
mkdir -p "$root"
mkdir "$dir"
printf 'time=%s version=%s unit=%s root=%s op=%s case=%s output=%s/runs\n' "$(date -Ins)" "$rev" "$unit" "$base" "$op" "${3:-}" "$base" > "$dir/request"
systemd-run --user --collect --unit="$unit" --property=Restart=no --working-directory="$base" /bin/bash "$base/rua_g2/job.sh" "$id" _worker "$rev" "$op" "${3:-}"

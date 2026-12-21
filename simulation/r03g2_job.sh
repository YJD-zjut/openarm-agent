#!/usr/bin/env bash
# Local isolated simulation only. No automatic restart, no credential forwarding.
set -eu
cd "$(dirname "$0")"
base=$PWD
root="$base/runs/g2-jobs"
python="$base/../../../v10/benchmark/bin/python"
export PYTHONPATH=../src:../integrations/codex_openarm_mcp/src:../deploy/monitor:.
umask 077
mkdir -p "$root"
id=$1; shift
[[ $id =~ ^[A-Za-z0-9_-]+$ ]]
dir="$root/$id"
unit="evorua-$id"
case "$1" in
 status)
    systemctl --user show "$unit" -p ActiveState -p Result -p MainPID || :
    cat "$dir"/start "$dir"/exit 2>/dev/null || :
    tail -n 3 "$dir/log" 2>/dev/null || :; exit 0;;
 _worker)
    shift
    exec >>"$dir/log" 2>&1
    trap 'status=$?; printf "%s exit=%d\n" "$(date -Ins)" "$status" >"$dir/end.tmp"; mv "$dir/end.tmp" "$dir/exit"' EXIT
    printf '%s pid=%s version=%s\n' "$(date -Ins)" "$$" "$(git rev-parse HEAD)" >"$dir/start"
    cat /proc/self/cgroup >>"$dir/start"
    if [[ $1 = service ]]; then
        cd ../../../../openarm-rua-local
        export HOME=$PWD/runtime/home PATH=$PWD/runtime/py/bin:$PATH
        unset PYTHONPATH
        bash scripts/gpu-check.sh
        runtime/basalt/bin/basalt serve --config "$PWD/configs/live.json"
    elif [[ $1 = check ]]; then
        "$python" -c 'import time,os,r03g2;time.sleep(2);print("isolated process",os.getpid())'
    else
        exec 9>"$root/writer.lock"
        flock -n 9 || exit 73
        "$python" -u "$@"
    fi
    exit 0;;
esac
case "$1" in
  service|check|r04b_phase.py|r04b_live.py|r04b_tasks.py|r04b_motion.py|r04b_free.py|r04b_read.py|r03g_open.py|r03g2_probe.py|r03g2_live.py|r03g2_recall.py|r04_duplex.py|r04_wrist.py|r04_probe.py|r04_load.py|r04_continuous.py|r04_pose_probe.py|r04_tracking_probe.py|r04a_watch.py|r04a_transfer.py|r04a_load.py) ;;
  *) exit 64;;
esac
mkdir "$dir"
printf '%q ' "$@" >"$dir/argv"
systemd-run --user --collect --unit="$unit" --property=Restart=no --working-directory="$base" /bin/bash "$base/r03g2_job.sh" "$id" _worker "$@"

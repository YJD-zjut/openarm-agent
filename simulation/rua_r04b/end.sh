#!/bin/bash
set -euo pipefail
umask 077
d=$(dirname "$0"); j=$(dirname "$d")
exec >>"$d/log" 2>&1
trap 'rc=$?; echo "$(date -Ins) $rc" > "$d/exit"' EXIT
date -Ins >"$d/start"; cat /proc/self/cgroup >>"$d/start"
finish_client(){
 local tag=$1 gpu=$2 p=$j/R04M-RB03$1
 while systemctl --user is-active --quiet evorua-R04M-RB03$tag; do sleep 15; done
 grep ' 0$' "$p/exit"
 local rid=$(head -1 "$p/log"|cut -d' ' -f2)
 test "$rid" = "$(basename "$(tail -1 "$p/log")")"
 test -f runs/$rid/events.json
 ssh -T -o RemoteCommand=none -o BatchMode=yes evorua "cd /data/vla/YJD_rua; python3 - $gpu" <"$d/release.py"
 sleep 3
 rsync -a -e 'ssh -T -o RemoteCommand=none -o BatchMode=yes' evorua:/data/vla/YJD_rua/experiments-lite/R04M-SVC13G$gpu/ "$j/R04M-SVC13G$gpu/server/"
 grep ' 15$' "$j/R04M-SVC13G$gpu/server/exit"
 test "$(git rev-parse HEAD)" = "$(cat "$d/rev")"
 bash rua_r04/job.sh R04M-RB04$tag isolated -m rua_r04b.score runs/$rid
 while systemctl --user is-active --quiet evorua-R04M-RB04$tag; do sleep 1; done
 grep ' 0$' "$j/R04M-RB04$tag/exit"
}
tags=(A B C D)
pids=()
for i in {0..3};do finish_client ${tags[$i]} $i & pids+=("$!");done
rc=0
for pid in "${pids[@]}";do wait "$pid" || rc=1;done
test "$rc" = 0
systemctl --user stop evorua-R04M-SSH07

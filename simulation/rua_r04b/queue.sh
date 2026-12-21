#!/bin/bash
# One independent queue per GPU. Failure of another slot is not permission to retry.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
j=$HOME/evorua-sim-runtime/R04M-jobs
g=$1
case $g in
2) t=C; mode=change; previous=R04M-RB11B;;
3) t=D; mode=ordinary; previous=R04M-SVC13G3;;
*) exit 64;;
esac
d=$j/R04M-QUEUE14G$g
test ! -e "$d/start"
exec >>"$d/log" 2>&1
trap 'rc=$?; echo "$(date -Ins) $rc" > "$d/exit"' EXIT
echo "$(date -Ins) pid=$$" >"$d/start"
cat /proc/self/cgroup >>"$d/start"
remote=/data/vla/YJD_rua/experiments-lite
opts=(-T -o BatchMode=yes -o RemoteCommand=none)
bridge=R04M-SVC14G$g
while [[ ! -s "$j/$previous/server/exit" ]];do
 if [[ $g = 2 ]] && ssh "${opts[@]}" evorua "test -s $remote/$previous/exit";then
   rsync -a -e 'ssh -T -o RemoteCommand=none -o BatchMode=yes' "evorua:$remote/$previous/" "$j/$previous/server/"
   break
 fi
 sleep 20
done
if [[ $g = 2 ]];then
 grep ' 0$' "$j/$previous/server/exit"
 test "$(wc -l < "$j/$previous/server/output.jsonl")" = 6
else
 grep ' 15$' "$j/$previous/server/exit"
 test -s "$j/$previous/server/monitor_stop.json"
fi
test "$(git rev-parse HEAD)" = "$(cat "$d/rev")"
bash rua_r04a/deploy.sh "$g" 14
while ! ssh "${opts[@]}" evorua "test -s $remote/$bridge/ready.json";do
 if ssh "${opts[@]}" evorua "test -s $remote/$bridge/exit";then exit 70;fi
 sleep 10
done
curl -fsS "http://127.0.0.1:1864$g/" >"$d/ready.json"
waitfor(){
 while systemctl --user is-active --quiet "evorua-$1";do sleep 10;done
 grep ' 0$' "$j/$1/exit"
}
tag=R04M-RB16$t
bash rua_r04/job.sh "$tag" isolated -m rua_r04b.decision "$tag" "$mode" "$g"
waitfor "$tag"
rid=$(head -1 "$j/$tag/log"|cut -d' ' -f2)
test "$rid" = "$(basename "$(tail -1 "$j/$tag/log")")"
test -f "runs/$rid/events.json"
ssh "${opts[@]}" evorua "cd /data/vla/YJD_rua; python3 - $g" <rua_r04b/release14.py
sleep 4
rsync -a -e 'ssh -T -o RemoteCommand=none -o BatchMode=yes' "evorua:$remote/$bridge/" "$j/$bridge/server/"
grep ' 15$' "$j/$bridge/server/exit"
bash rua_r04/job.sh "R04M-RB17$t" isolated -m rua_r04b.score "runs/$rid"
waitfor "R04M-RB17$t"
if [[ -s $j/R04M-RB17C/exit && -s $j/R04M-RB17D/exit ]];then systemctl --user stop evorua-R04M-SSH08;fi

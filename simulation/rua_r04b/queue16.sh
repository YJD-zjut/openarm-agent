#!/bin/bash
# One independent queue per GPU. Failure of another slot is not permission to retry.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
j=$HOME/evorua-sim-runtime/R04M-jobs
g=$1
case $g in
0) t=A; mode=E01;;
2) t=C; mode=E03;;

*) exit 64;;
esac
d=$j/R04M-QUEUE16G$g
test ! -e "$d/start"
exec >>"$d/log" 2>&1
trap 'rc=$?; echo "$(date -Ins) $rc" > "$d/exit"' EXIT
echo "$(date -Ins) pid=$$" >"$d/start"
cat /proc/self/cgroup >>"$d/start"
remote=/data/vla/YJD_rua/experiments-lite
opts=(-T -o BatchMode=yes -o RemoteCommand=none)
bridge=R04M-SVC16G$g
test "$(git rev-parse HEAD)" = "$(cat "$d/rev")"
bash rua_r04a/deploy.sh "$g" 16
while ! ssh "${opts[@]}" evorua "test -s $remote/$bridge/ready.json";do
 if ssh "${opts[@]}" evorua "test -s $remote/$bridge/exit";then exit 70;fi
 sleep 10
done
curl -fsS "http://127.0.0.1:1884$g/" >"$d/ready.json"
waitfor(){
 while systemctl --user is-active --quiet "evorua-$1";do sleep 10;done
 grep ' 0$' "$j/$1/exit"
}
tag=R04M-RB43$t
bash rua_r04/job.sh "$tag" isolated -m rua_r04b.diverse "$tag" "$mode" "$g"
waitfor "$tag"
rid=$(head -1 "$j/$tag/log"|cut -d' ' -f2)
test "$rid" = "$(basename "$(tail -1 "$j/$tag/log")")"
test -f "runs/$rid/events.json"
ssh "${opts[@]}" evorua "cd /data/vla/YJD_rua; python3 - $g" <rua_r04b/release16.py
sleep 4
rsync -a -e 'ssh -T -o RemoteCommand=none -o BatchMode=yes' "evorua:$remote/$bridge/" "$j/$bridge/server/"
grep ' 15$' "$j/$bridge/server/exit"
bash rua_r04/job.sh "R04M-RB44$t" isolated -m rua_r04b.score "runs/$rid"
waitfor "R04M-RB44$t"
bash rua_r04/job.sh "R04M-RB45$t" isolated -m rua_r04a.episode_read runs "$t" 43 44 16
waitfor "R04M-RB45$t"
if [[ -s $j/R04M-RB45A/exit && -s $j/R04M-RB45C/exit ]];then systemctl --user stop evorua-R04M-SSH10;fi

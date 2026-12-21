#!/bin/bash
# Laptop. Copy only frozen scripts; actual model workers belong to remote tmux.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
test -z "$(git status --porcelain -- .)"
rev=$(git rev-parse HEAD)
gpu=$1
[[ $gpu =~ ^[0-3]$ ]]
family=${2:-11}
[[ $family = 11 || $family = 12 || $family = 13 || $family = 14 || $family = 15 || $family = 16 || $family = 17 ]]
id=R04M-SVC${family}G$gpu
d=$HOME/evorua-sim-runtime/R04M-jobs/$id
mkdir "$d"
cp rua_r04/{server_pool.sh,r04_efficient.py} "$d"
cp rua_r04/open_worker_thinking.py "$d/open_worker.py"
cp rua_r04/thinking.py "$d/r04_thinking.py"
cp rua_r04a/failure.py "$d/r04_failure.py"
cp ../deploy/monitor/{native_feedback,native_boolean_worker}.py "$d"
cd "$d"
sha256sum *.py server_pool.sh >hashes
echo "$(date -Ins) $rev robot-04 GPU$gpu bash server_pool.sh $id" >request
remote=/data/vla/YJD_rua/experiments-lite/$id
sshopt=(-T -o BatchMode=yes -o RemoteCommand=none)
ssh "${sshopt[@]}" evorua "umask 077; mkdir '$remote'"
rsync -a -e 'ssh -T -o BatchMode=yes -o RemoteCommand=none' *.py server_pool.sh hashes request "evorua:$remote/"
ssh "${sshopt[@]}" evorua "cd '$remote'; mv request registration; tmux -L rua04m new-session -d -s $id 'bash $remote/server_pool.sh $id'"

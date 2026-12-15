#!/bin/bash
set -euo pipefail
D=$(cd "$(dirname "$0")";pwd -P)
source "$D/isolate.sh"
cd "$1"
exec >>native.log 2>&1
parent=$P/results/A34-JmQkCfnE
while [[ ! -f $parent/exit-code ]];do sleep 5;done
sleep 3
(cd "$parent";test "$(cat exit-code)" = 0;sha256sum -c SHA256SUMS --quiet)
echo "$(date -Is) $(git -C "$D" rev-parse HEAD)"
ln -s "$parent/setup" setup
ln -s "$parent"/*.npy "$parent"/{clip,qwen}*.json .
A=$P/releases/b0836c03ace87745a5d9142bfeba4fe4d8fe3027/env/bin/python
for mode in native score;do "$A" -Bu "$D/eval34.py" "$mode" "$P";done
date -Is
find . -type f ! -name SHA256SUMS -print0|sort -z|xargs -0 sha256sum >SHA256SUMS

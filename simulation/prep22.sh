#!/bin/bash
set -eu
cd "$(dirname "$0")"
ws=$(realpath ../../..)
d="$ws/a22"
mkdir "$d"
mkdir -p "$d/simulation/runs"
for f in docs integrations src config external assets;do ln -s "$(realpath ../$f)" "$d/$f";done
cp *.py batch22.sh audit22.sh "$d/simulation/"
cd "$d/simulation"
sed -i "s/==.v19e./=='a22'/;s/if np.linalg.norm(end-start)/if self.ops < 2 or np.linalg.norm(end-start)/" via19e.py
python3 -B via19e.py
sed -i 's/count >= 230/count >= 400/;s/count + 6 > 230/count + 6 > 400/' panda11.py
sed -i 's/len(t)<=230/len(t)<=400/' audit19d.py
bash ../../v18j/bench reset22.py

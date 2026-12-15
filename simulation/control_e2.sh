# Post-hoc deterministically replay E1 tight crop. Never imported by the actor.
set -eu
src=$PWD
dest=$(realpath ../../e2)/control
mkdir -p "$dest" ../../e2/v19e/simulation
for x in v10 env v18i v18j;do test -e ../../e2/$x || ln -s "$(realpath ../../$x)" ../../e2/$x;done
for x in docs integrations src config external assets;do test -e ../../e2/v19e/$x || ln -s "$(realpath ../$x)" ../../e2/v19e/$x;done
for x in cross14 QA18f DD18f $(python3 -c 'import json,sys;print(*[json.load(open(p))["run"] for p in sys.argv[1:]])' runs/{QA,DD}18f/P8/run.json); do
 mkdir -p ../../e2/v19e/simulation/runs
 test -e ../../e2/v19e/simulation/runs/$x || ln -s "$src/runs/$x" ../../e2/v19e/simulation/runs/$x
done
cd ../../e2/v19e/simulation
source ../../v18i/env
for x in TA TB TC TD;do
 test ! -e runs/${x}18f || exit 2
 cp "$src"/*.py .
 if [[ $x == TB || $x == TD ]];then
   sed -i 's/count >= 230/count >= 400/;s/count + 6 > 230/count + 6 > 400/' panda11.py
   sed -i 's/len(t)<=230/len(t)<=400/' audit19d.py
 fi
 method=tight
 if [[ $x == TC || $x == TD ]];then
    sed -i 's/if np.linalg.norm(end-start)/if self.ops < 2 or np.linalg.norm(end-start)/' via19e.py
    python3 -B via19e.py
    method=via
 fi
 ../../env/bin/python -B budget19e.py "$x" "$method" >"$dest/$x.log" 2>&1
 bash ../../v18j/bench audit19d.py "$x/P8" >"../$x.audit" 2>>"$dest/$x.log"
done
python3 -B score19e.py ../T?.audit >"$dest/scores.jsonl"

set -eu
src=$PWD
root=$(realpath ../../e2)
mkdir -p "$root"/{docs,simulation/runs}
for n in docs/v25_calibration integrations src config external assets;do test -e "$root/$n" || ln -s "$src/../$n" "$root/$n";done
for n in cross14 QA18f $(python3 -c 'import json,sys;print(*[json.load(open(p))["run"] for p in sys.argv[1:]])' runs/QA18f/P{7,8}/run.json);do test -e "$root/simulation/runs/$n" || ln -s "$src/runs/$n" "$root/simulation/runs/$n";done
cd "$root/simulation"
source ../../v18i/env
for x in FAP8 FBP8 FCP8 FDP8 FSP8 FTP8 FFP8 FDP7 FFP7;do
 m=${x:0:2}; k=${x:2}
 test ! -e runs/${m}18f/$k || continue
 cp "$src"/*.py .
 sed -i "s/==.v19e./=='e2'/" via19e.py
 if [[ $m != FA && $m != FB ]];then
   sed -i 's/if np.linalg.norm(end-start)/if self.ops < 2 or np.linalg.norm(end-start)/' via19e.py
   python3 -B via19e.py
 fi
 if [[ $m != FA && $m != FC ]];then
  sed -i 's/count >= 230/count >= 400/;s/count + 6 > 230/count + 6 > 400/' panda11.py
 fi
 sed -i 's/len(t)<=230/len(t)<=400/' audit19d.py
 sha256sum bridge11.py panda11.py fork19d.py experiment_e2.py > "../$x.sha"
 ../../env/bin/python -B experiment_e2.py "$m" "$k" >"../$x.log" 2>&1
 bash ../../v18j/bench audit19d.py "$m/$k" >"../$x.audit" 2>>"../$x.log"
done

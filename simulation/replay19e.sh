set -eu
src=$PWD
[[ "$1" =~ ^E[A-Z][A-Z0-9]*$ ]] || exit 2
[[ ! -e "../../v19e/simulation/runs/${1}18f" ]] || exit 3
mkdir -p ../../v19e/docs
for n in docs/v25_calibration integrations src config external assets; do test -e ../../v19e/$n || ln -s "$src/../$n" ../../v19e/$n; done
mkdir -p ../../v19e/simulation/runs
cp *.py ../../v19e/simulation/
cd ../../v19e/simulation
for n in cross14 QA18f DD18f $(python3 -c 'import json,sys;print(*[json.load(open(p))["run"] for p in sys.argv[1:]])' "$src"/runs/{QA,DD}18f/P8/run.json); do
  test -e runs/$n || ln -s "$src/runs/$n" runs/$n
done
sed -i 's/count >= 230/count >= 400/;s/count + 6 > 230/count + 6 > 400/' panda11.py
sed -i 's/len(t)<=230/len(t)<=400/' audit19d.py
source ../../v18i/env
[[ "$2" =~ ^(54|90)$ && "$3" =~ ^(original|alternate|visual|tight|via)$ ]] || exit 2
sed -i "s/range(54)/range($2)/" panda11.py
if [[ "$3" == via ]]; then python3 -B via19e.py; fi
export MUJOCO_GL=egl
../../env/bin/python -B budget19e.py "$1" "$3"
bash ../../v18j/bench audit19d.py "$1/P8" > "../$1.audit"

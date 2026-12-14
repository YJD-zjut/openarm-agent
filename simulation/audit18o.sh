set -eu
o=../../v18o
cases=()
for slot in runs/O[ABC]18f/*/run.json; do
 dir=${slot%/run.json};key=${dir##*/};prefix=${dir%/*};prefix=${prefix#runs/}
 cases+=("${prefix%18f}/$key")
done
bash ../../v18j/bench audit18o.py "${cases[@]}" >"$o/evaluation" 2>"$o/eval.err"
python3 -B assess18o.py >"$o/stats"
../../env/bin/python -B harvest18o.py >"$o/harvest"
PYTHONPATH="$(realpath ../../v10/torchlib)" ../../v10/benchmark/bin/python -B loader18o.py ../../v18{m,n,o}/data >"$o/loader"
python3 -B choice18o.py >"$o/choices"

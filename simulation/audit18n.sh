set -eu
out=../../v18n
cases=()
for slot in runs/N*18f/*/run.json;do
 dir=${slot%/run.json};key=${dir##*/};prefix=${dir%/*};prefix=${prefix#runs/}
 cases+=("${prefix%18f}/$key")
done
bash ../../v18j/bench audit18n.py "${cases[@]}" >"$out/evaluation" 2>"$out/eval.err"
bash ../../v18j/bench release18n.py N3MB NX3MB NZ3MB NY3MB >"$out/table" 2>"$out/table.err"
python3 -B summarize18n.py >"$out/stats"
python3 -B match18n.py >"$out/checks"
../../env/bin/python -B export18n.py

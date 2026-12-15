set -eu
o=../../v19d
cases=()
for f in runs/{QA,D[DNTXZG]}18f/*/run.json;do
 d=${f%/run.json};m=${d%/*};m=${m#runs/};cases+=("${m%18f}/${d##*/}")
done
bash ../../v18j/bench audit19d.py "${cases[@]}" >"$o/evaluation" 2>"$o/aerr"
python3 -B assess19d.py >"$o/stats"

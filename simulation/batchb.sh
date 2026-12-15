set -eu
cd "$(dirname "$0")"
for i in 3103 3104;do
(
set -e
for m in .8 .12;do
 for a in low k0 k4 k6 k7 k8 k10 k14;do
 bash runb.sh run "$i" "$m" 45 "$a"
 done
done
bash runb.sh score "$i" > "../../$i.jsonl"
) > "../../$i.log" 2>&1 &
done
wait

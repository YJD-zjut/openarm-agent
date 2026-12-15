set -eu
cd "$(dirname "$0")"
if [[ $# == 0 ]];then seq 3101 3106|xargs -P2 -n1 bash batch26.sh;exit;fi
i=$1
exec >"../../$i.log" 2>&1
bash run26.sh gen "$i"
for m in .12 .8;do
 for arm in "45 std" "45 low" "51 low" "45 slow";do
  bash run26.sh run "$i" "$m" $arm
 done
done
bash run26.sh score "$i" >"../../$i.jsonl"

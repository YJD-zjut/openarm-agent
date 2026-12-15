set -eu
for mode in GA GB GC GD; do
 for k in P7 J7 P8 J8; do
  echo "$mode $k"
 done
done | xargs -n2 -P2 bash -c 'test ! -e "runs/${1}18f/$2" || exit 0; bash hm.sh grasp31.py "$1" "$2" > "../../$1-$2.log" 2>&1' _

set -eu
for item in CA/U3 CR/U3 CC/U3 CG/U3 CP/U3 CC/K3 CP/K3 CR/K3 CA/K3 CG/K3 CG/J7 CR/J7 CP/J7 CC/J7 CA/J7 CQ/U3 CQ/J7;do
 m=${item%/*}; k=${item#*/}
 echo $item >>../../order
 bash hm.sh live35.py $m $k >../../$m$k.log 2>&1
 test -s runs/${m}18f/$k/run.json
done
bash benchha.sh score35.py $(cat ../../order) >../../eval.log 2>../../eval.err

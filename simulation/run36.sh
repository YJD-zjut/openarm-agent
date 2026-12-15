set -eu
for i in CPU3DN CPU3DI CPK3DI CPK3DN CGJ7DN CGJ7DI;do
 m=${i:0:2};k=${i:2:2};b=${i:4}
 bash hm.sh matched36.py "$m" "$k" "$b" >../../d36/$b$k.log 2>&1
 test -f runs/$(python3 -c "import json;print(json.load(open('runs/${b}18f/$k/run.json'))['run'])")/handoff.json
done
bash benchha.sh score36.py {DN,DI}/{U3,K3,J7} >../../d36/paired.log 2>../../d36/paired.err
bash hm.sh check34.py {DN,DI}/{U3,K3,J7} >../../d36/paired.jsonl

set -eu
for i in CPU3CR CPU3CP CPK3CP CPK3CR CGJ7CR CGJ7CP; do
 m=${i:0:2}; k=${i:2:2}; arm=${i:4}; b=B${arm:1}
 bash hm.sh paired35.py "$m" "$k" "$arm" >../../$b$k.log 2>&1
 test -f runs/$(python3 -c "import json;print(json.load(open('runs/${b}18f/$k/run.json'))['run'])")/handoff.json
done
bash benchha.sh score35.py {BR,BP}/{U3,K3,J7} >../../paired.log 2>../../paired.err
bash hm.sh check34.py {BR,BP}/{U3,K3,J7} >../../paired.jsonl

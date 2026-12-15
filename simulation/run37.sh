set -eu
d=../../d37
for name in XAFI XRFI XPFI XRCP XPCP XACP XPCG XACG XRCG;do
 bash hm.sh alt37.py ${name:2} U3 ${name:0:2} >$d/$name.log 2>&1
 test -f runs/$(python3 -c "import json;print(json.load(open('runs/${name}18f/U3/run.json'))['run'])")/handoff.json
done
bash benchha.sh score37.py {XA,XR,XP}{FI,CP,CG}/U3 >$d/paired.log 2>$d/paired.err
bash hm.sh check34.py {XA,XR,XP}{FI,CP,CG}/U3 >$d/paired.jsonl

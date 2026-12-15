set -eu
d=../../d40
for k in U3 K P7 J7;do
 bash hm.sh closed40.py FZ $k >$d/FZ$k.log 2>&1
done
for k in U3 K P7 J7;do
 bash hm.sh closed40.py OZ $k >$d/OZ$k.log 2>&1
done
names=$(for path in runs/{FZ,OZ}18f/*/run.json;do test -e "$path" && echo "$path"|cut -d/ -f2,3|sed s/18f//;done)
bash benchha.sh score40.py $names >$d/paired.log 2>$d/paired.err
bash hm.sh check34.py $names >$d/paired.jsonl

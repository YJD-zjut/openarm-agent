set -eu
d=../../d41
cases='B42 K43 K41 B44 K42 B43 B41 K44'
args=''
for k in $cases;do
 bash hm.sh agent41.py $k >$d/$k.log 2>&1
 args="$args YA/$k"
done
bash benchha.sh score41.py $args >$d/paired.log 2>$d/paired.err
bash hm.sh check34.py $args >$d/paired.jsonl

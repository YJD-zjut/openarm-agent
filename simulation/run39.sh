set -eu
d=../../d39
for k in P5 P7 K K3 J7; do for a in NO NM;do
 bash hm.sh route39.py $a $k >$d/$a$k.log 2>&1
done;done
bash benchha.sh score39.py {NO,NM}/{P5,P7,K,K3,J7} >$d/paired.log 2>$d/paired.err

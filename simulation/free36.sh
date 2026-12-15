set -eu
for i in FIU3 FNU3 FNK3 FIK3 FIJ7 FNJ7;do
 b=${i:0:2}; k=${i:2:2}
 bash hm.sh free36.py "$b" "$k" >../../d36/$b$k.log 2>&1
done
bash benchha.sh score36.py {FN,FI}/{U3,K3,J7} >../../d36/free.log 2>../../d36/free.err
bash hm.sh check34.py {FN,FI}/{U3,K3,J7} >../../d36/free.jsonl

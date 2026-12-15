set -eu
d=../../d38
for a in L M;do for s in XACP XACG XRCP XPFI; do
 bash hm.sh branch38.py $a $s >$d/$a$s.log 2>&1
 grep -q '^place_on_support' $d/$a$s.log
done;done
bash benchha.sh score38.py {L,M}{XACP,XACG,XRCP,XPFI}/U3 >$d/paired.log 2>$d/paired.err
bash hm.sh check34.py {L,M}{XACP,XACG,XRCP,XPFI}/U3 >$d/paired.jsonl

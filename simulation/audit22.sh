#!/bin/bash
set -eu
letters=ABCDEFGHIJKLMNOPQRSTUVWXYZ
source ../../v18i/env
export LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg)
a(){
 local mode=$1 k=$2 f=../$3.audit
 if [[ ! -s $f ]];then
  bash ../../v18j/bench audit19d.py "$mode/$k" >"$f.tmp"
  grep -q '^MROW ' "$f.tmp"
  mv "$f.tmp" "$f"
 fi
}
for q in "$@";do
 read -r first second <<<"$q"
 for k in "$first" "$second";do
  python3 -B check21.py QA "$k"
  a QA "$k" "${k}QA"
 done
 rr=$(cd .. && python3 -B simulation/pair22.py "$first")
 for j in $rr;do
  mode=X${letters:$j:1}
  if [[ ! -s ../$mode$first.audit ]];then
   ../../env/bin/python -B branch20a2.py "$first" "$j"
   a "$mode" "$first" "$mode$first"
  fi
 done
done

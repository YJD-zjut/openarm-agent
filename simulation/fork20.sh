#!/bin/bash
set -eu
letters=ABCDEFGHIJKLMNOPQRSTUVWXYZ
source ../../v18i/env
export LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg)
for k in "$@";do
 ranks=$(../../env/bin/python -B branch20a2.py "$k")
 for j in $ranks;do
  mode=X${letters:$j:1}
  if [[ -s ../$mode$k.audit ]];then continue;fi
  ../../env/bin/python -B branch20a2.py "$k" "$j"
  bash ../../v18j/bench audit19d.py "$mode/$k" > "../$mode$k.audit"
 done
done

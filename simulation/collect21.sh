#!/bin/bash
set -eu
source ../../v18i/env
export LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg)
for k in P31 J32 P33 J34 P35 J36; do
 python3 -c "import json,sys;sys.exit(not json.load(open('runs/cross14/20${k:1}/source.json'))['valid'])" || continue
 modes="QA QB"; if [[ $k == J* ]];then modes="QB QA";fi
 for m in $modes;do
  [[ ! -f runs/${m}18f/$k/run.json ]] || continue
  ../../env/bin/python -B collect21.py "$k" "$m" >../$k$m.log 2>&1
 done
done

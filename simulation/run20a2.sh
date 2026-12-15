#!/bin/bash
# Run after prep20.sh, with local Basalt already loaded. No server control.
set -eu
cd "$(dirname "$0")/../../../a20/simulation"
source ../../v18i/env
export LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg)
for k in P21 P24 P22 P23;do
 ../../env/bin/python -B natural20.py "$k" >../$k.log 2>&1
 bash ../../v18j/bench audit19d.py "QA/$k" > "../$k.audit" 2>>"../$k.log"
done

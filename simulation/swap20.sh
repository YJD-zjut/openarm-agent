#!/bin/bash
set -eu
source ../../v18i/env
export LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg)
for pair in 'P21 P22' 'P22 P21'; do
 read -r from to <<<"$pair"
 ../../env/bin/python -B swap20a2.py "$from"
 bash ../../v18j/bench audit19d.py "YZ/$to" > "../YZ$to.audit"
done

#!/bin/bash
set -eu
d=../../v19a
export PYTHONDONTWRITEBYTECODE=1
bash ../../v18j/bench audit19a.py QA/P7 QA/J7 QA/P8 QA/J8 >"$d/evaluation" 2>"$d/eval.err"
../../env/bin/python -B admit19a.py
source ../../v18i/env
../../env/bin/python -B contrast19a.py

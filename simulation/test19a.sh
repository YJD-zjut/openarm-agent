#!/bin/bash
set -eu
o=../../v19a
f=$(find "$o/model" -name '*.safetensors' -type f)
test "$(stat -c%s "$f")" = 1746942600 || { echo "Incomplete weights" >&2; exit 1; }
test ! -e "$o/adapter" || { echo "Adapter exists. Run reload only." >&2; exit 1; }
bash cpu19a.sh adapter19a.py step >"$o/step" 2>&1
bash cpu19a.sh adapter19a.py reload >"$o/reload" 2>&1

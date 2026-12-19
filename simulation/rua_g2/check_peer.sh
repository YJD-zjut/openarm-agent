#!/usr/bin/env bash
# Only local hash-verified export of the registered Scientist simulation tree.
set -euo pipefail
D="$PWD/rua_g"
peer=$1
shift
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$peer:$PYTHONPATH"
cd "$peer"
for data in "$@"; do
    echo "======== $data"
    python3 -u "$D/gs.py" "$data"
done
python3 "$D/../rua_g2/transfers.py" G2S01 G2S02
python3 "$D/../rua_g2/cross.py"
python3 "$D/../rua_g2/peer_controls.py"
python3 r03d_place_score.py G2S01 G2S02 G2S06
cmp r03c_data/FS55/evaluation/trace.jsonl r03c_data/G2S06/evaluation/trace.jsonl
echo 'FS55 and G2S06 traces identical'

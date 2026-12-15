set -euo pipefail
cd "$(dirname "$0")"
test "$(wc -l <runs/swap.jsonl)" = 96
bash sim27.sh predict >../../fit
sha256sum runs/{choices.json,*.jsonl} >../../frozen
bash sim27.sh act 3200 3215 >../../motion.log 2>&1
bash sim27.sh score test >../../eval.log 2>&1
sha256sum -c ../../frozen
bash sim27.sh eval >../../result

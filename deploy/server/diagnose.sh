#!/bin/bash
set -euo pipefail
diag=$(cd "$(dirname "$0")" && pwd -P)
base=b0836c03ace87745a5d9142bfeba4fe4d8fe3027
source "/data/vla/YJD_rua/releases/$base/prod/deploy/server/activate.sh" openarm
[[ "$REV" == "$base" && "$diag" == "$P"/releases/*/prod/deploy/server ]]
test -z "$(git -C "$diag" status --porcelain)"
test -z "$(git -C "$W/prod" status --porcelain)"
patch=$(git -C "$diag" rev-parse HEAD)
out=$(mktemp -d "$P/results/${patch:0:12}-diagnosis-XXXXXXXX")
echo "$out"
archive(){
  rc=$?
  echo "$rc" > "$out/exit-code"
  (cd "$out" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
}
trap archive EXIT
exec >"$out/run.log" 2>&1
printf '%s\n' "$REV" "$patch" "$(date -u -Iseconds)" > "$out/version"
cd "$W/prod/simulation"
"$A/bin/python" -B "$diag/test_diag.py"
"$T/bin/python" -IB "$D/assets.py" verify "$P/input/EvoRUA-assets-18f" "$W"
old="$P/results/b0836c03ace8-smoke-jWnuGiDh"
(cd "$old" && sha256sum -c --quiet SHA256SUMS)
"$A/bin/python" -B "$diag/pixels.py" "$old" "$out" > "$out/smoke-rgb.json"
"$A/bin/python" -B "$diag/verify.py" openarm "$out"
rc=0
for i in 1 2; do
  dest="$out/$i"
  mkdir "$dest"
  "$B/bin/python" -B "$diag/verify.py" replay "$dest" || rc=1
  test "$(wc -l < "$dest/states.jsonl")" = 227
  "$A/bin/python" -B "$diag/pixels.py" "$dest" "$dest" > "$dest/rgb.json"
done
"$A/bin/python" -B "$diag/repeat.py" "$out" > "$out/repeat.txt"
if cmp "$out/1/states.jsonl" "$out/2/states.jsonl"; then
  echo "Repeated states, contacts and predicates identical"
else
  rc=1
fi
exit "$rc"

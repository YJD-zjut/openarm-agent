#!/bin/bash
set -euo pipefail
mode=${1:?smoke|replay|all}
source "$(dirname "$0")/activate.sh" openarm
: "${CUDA_VISIBLE_DEVICES:?one assigned numeric GPU required}"
: "${MUJOCO_EGL_DEVICE_ID:?explicit EGL index required}"
[[ "$mode" =~ ^(smoke|replay|all)$ ]]
cd "$W/prod/simulation"
test -z "$(git status --porcelain)"
out=$(mktemp -d "$P/results/${REV:0:12}-$mode-XXXXXXXX")
echo "$out"
archive(){
  rc=$?
  printf '%s\n' "$rc" > "$out/exit-code"
  (cd "$out" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
}
trap archive EXIT
exec >"$out/run.log" 2>&1
printf '%s\n' "$REV" "$mode" "$(date -u -Iseconds)" > "$out/version"
cp "$D"/*.lock "$D"/*.sha256 "$W"/*.installed "$W"/*.check "$out/"
for n in openarm libero; do
  cp "$P/wheels/$(sha256sum "$D/$n.lock"|cut -d' ' -f1)/SHA256SUMS" "$out/$n.wheels"
done
"$T/bin/python" -IB "$D/assets.py" verify "$P/input/EvoRUA-assets-18f" "$W"
if [[ $mode != replay ]]; then
  "$A/bin/python" -B "$D/verify.py" openarm "$out"
  for n in 1810 1811 1812 1813 1814 1815; do
    "$B/bin/python" -B "$D/verify.py" "$n" "$out"
  done
fi
if [[ $mode != smoke ]]; then
  "$B/bin/python" -B "$D/verify.py" replay "$out"
fi
"$T/bin/python" -IB "$D/compare.py" "$out"
date -u -Iseconds

set -eu
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"$P" -m unittest discover -s rua_r06
"$P" -m unittest rua_r07.test_pair rua_r07m.test_pull rua_r06m.test_continuation
for d in rua_r07/results/R07S*;do
 (cd "$d";sha256sum -c subset.sha256)
 tar xf "$d/subset.tar.xz" -C "$tmp"
 out="$tmp/analysis"
 mkdir -p "$out"
 root="$tmp/$("$P" -c 'import json,sys;print(json.load(open(sys.argv[1]))["run"])' "$d/session_cost.json")"
 "$P" -m rua_r07.analyze "$root" "$out"
 "$P" -m rua_r07.timeline "$root" >"$out/timeline.json"
 "$P" -m rua_r07.receipts "$root" >"$out/receipts.json"
 for f in "$out"/*.json;do cmp "$f" "$d/${f##*/}";done
 echo "$d OK"
done

set -eu
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor OPENARM_SIM_ROOT=$(realpath ../../..);
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"$P" -m unittest rua_r07b.test_spatial rua_r05.test_world_delta rua_r07.test_pair rua_r07m.test_pull rua_r06.test_latest
for d in rua_r07b/results/R07S*;do
 (cd "$d";sha256sum -c subset.sha256)
 tar xf "$d/subset.tar.xz" -C "$tmp"
 out="$tmp/analysis"
 mkdir -p "$out"
 root="$tmp/$("$P" -c 'import json,sys;print(json.load(open(sys.argv[1]))["run"])' "$d/session_cost.json")"
 "$P" -m rua_r07.analyze "$root" "$out"
 "$P" -m rua_r07.timeline "$root" >"$out/timeline.json"
 "$P" -m rua_r07.receipts "$root" >"$out/receipts.json"
 "$P" -m rua_r07b.measure "$root" >"$out/measure.json"
 "$P" -m rua_r07b.check_index "$root" >"$out/index.json"
 for f in "$out"/*.json;do cmp "$f" "$d/${f##*/}";done
 echo "$d OK"
done
"$P" -m rua_r07b.check_controls

set -eu
set -o pipefail
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
export OPENARM_SIM_ROOT=$(realpath ../../..)
py=$OPENARM_SIM_ROOT/v10/benchmark/bin/python
o=rua_r05/results
"$py" "$o/I01-historical/recheck.py" ../../r02-int/simulation/runs ../../r05-evidence/simulation/runs
"$py" -m unittest rua_r05m.{bridge,guard_feedback,guard,progress,resources}_test rua_r05.test_semantic_fixture
"$py" "$o/I01-H1415/check.py" | cmp - "$o/I01-H1415/result.json"
"$py" "$o/B04/check.py" | cmp - "$o/B04/metrics.json"
"$py" "$o/B05/static.py" "$1" | cmp - "$o/B05/static.txt"
"$py" "$o/B05/cross.py" "$1" | cmp - "$o/B05/cross.txt"
"$py" "$o/B02/interaction.py" "$1/M05-POST17/raw.tar.xz" | cmp - "$o/B02/interaction.txt"
git diff --exit-code d9612654 HEAD -- "$o/S030" "$o/S031"
echo 'rechecks OK'
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for id in S030 S031; do
    root=$o/$id
    (cd "$root" && sha256sum -c subset.sha256 && sha256sum -c evidence.sha256)
    tar -xJf "$root/subset.tar.xz" -C "$tmp"
    if [ "$id" = S030 ]; then
        p="$tmp/86c048b6b06d42f0aa359180918a5683"
        for script in handoff lower release; do
            "$py" "$root/$script.py" "$p" | cmp - "$root/$script.json"
        done
    else
        p="$tmp/db74063aa60d4f2597373c49df7675f7"
        "$py" "$root/verify.py" "$p" | cmp - "$root/verify.json"
    fi
    "$py" -m rua_r05.ordered_placements "$p" | cmp - "$root/placements.json"
    echo "$id originals and placement match"
done

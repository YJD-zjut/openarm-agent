#!/usr/bin/env bash
# Run from simulation/ with the Panda interpreter and management checkout.
set -euo pipefail
p=${1:?python}; m=${2:?management}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
src=$tmp/rua_r06m
mkdir "$src"
touch "$src/__init__.py"
export PYTHONPATH="$tmp:$PWD:$PWD/..:$PWD/../src:$PWD/../integrations/codex_openarm_mcp/src"
unset PYTHONOPTIMIZE
for f in probability_regions source_integrity_probe regions_verify openarm_feed publication_overlap; do
    git show "54a0d870:simulation/rua_r06m/$f.py" > "$src/$f.py"
done
git show c697447c:simulation/rua_r06m/probability_regions.py > "$tmp/old.py"
git show 091d15b5:simulation/rua_r06m/openarm_feed.py > "$tmp/prior.py"
git -C "$m" show ee1f11f9:research/r06_monitor/M07-REGIONS/originals.tar.xz > "$tmp/source.tar.xz"
echo "89334805b1f871827046f4acc535997df679ed63b494466f555bcd65da03be63  $tmp/source.tar.xz" | sha256sum -c --status
tar -xJf "$tmp/source.tar.xz" -C "$tmp"
for v in old fixed; do
    reg=$tmp/old.py
    feed=$tmp/prior.py
    if [[ $v == fixed ]]; then
        reg=$src/probability_regions.py
        feed=$src/openarm_feed.py
    fi
    mkdir "$tmp/$v" "$tmp/feed-$v"
    R04_OUTPUT=$tmp/$v "$p" -m rua_r06m.source_integrity_probe "$reg" "$v"
    R04_OUTPUT=$tmp/feed-$v "$p" -m rua_r06m.publication_overlap "$feed" "$tmp/inputs" "$v"
done
export OPENBLAS_VERBOSE=2
"$p" -m rua_r06.compare_region_geometry "$tmp"
"$p" -m rua_r06m.regions_verify "$tmp"

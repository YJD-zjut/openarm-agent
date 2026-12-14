#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/activate.sh" openarm
cd "$D"
[[ -z "$(git status --porcelain)" ]]
test "$("$T/bin/python" -I -c 'import sys;print(sys.version.split()[0])')" = 3.10.22
(cd "$P/input/EvoRUA-assets-18f" && sha256sum --quiet -c "$D/assets.sha256")
seed="$P/input/EvoRUA-wheel-seed"
(cd "$seed" && sha256sum --quiet -c "$D/seed.sha256" && diff -u <(cut -c67- "$D/seed.sha256") <(printf '%s\n' *.whl))
exec 9>"$W/setup.lock"
flock -n 9
if [[ ! -d $W/assets ]]; then
  git init -q "$W/assets"
fi
pin=e7deadedb4efab16f7ae9dae0261bcefc726ae6e
if ! git -C "$W/assets" rev-parse --verify HEAD >/dev/null 2>&1; then
  git -C "$W/assets" fetch --depth 1 https://github.com/enactic/openarm_mujoco.git "$pin"
  git -C "$W/assets" checkout --detach FETCH_HEAD
fi
test "$(git -C "$W/assets" rev-parse HEAD)" = "$pin"
test -z "$(git -C "$W/assets" status --porcelain)"
for n in openarm libero; do
  v="$A"; [[ $n == openarm ]] || v="$B"
  wh="$P/wheels/$(sha256sum "$n.lock"|cut -d' ' -f1)"
  mkdir -p "$wh"
  exec 8>"$wh/.lock"
  flock -n 8
  if [[ ! -f "$wh/SHA256SUMS" ]]; then
    if [[ $n == openarm ]]; then cp "$seed"/urdf_parser_py-*.whl "$wh/"; else cp "$seed"/{gym,bddl,evdev}-*.whl "$wh/"; fi
    "$T/bin/python" -I -m pip download --no-deps --only-binary=:all: --find-links "$seed" --dest "$wh" -r "$n.lock"
    (cd "$wh" && sha256sum ./*.whl > SHA256SUMS)
  fi
  (cd "$wh" && sha256sum -c SHA256SUMS --quiet && diff -u <(cut -c67- SHA256SUMS) <(printf '%s\n' ./*.whl))
  if [[ ! -e $v ]]; then
    "$T/bin/python" -I -m venv "$v"
  fi
  [[ -f "$v/pyvenv.cfg" && $(realpath "$v") == "$v" ]]
  test "$("$v/bin/python" -I -c 'import sys;print(sys.prefix)')" = "$v"
  if [[ ! -f "$W/$n.ready" ]]; then
    "$v/bin/python" -I -m pip install --no-index --no-deps --find-links "$wh" -r "$n.lock"
  fi
  "$v/bin/python" -I - "$n.lock" <<'PY'
import sys,importlib.metadata as md
for line in open(sys.argv[1]):
    name,ver=line.strip().split('==')
    if md.version(name)!=ver: raise RuntimeError(name)
PY
  "$v/bin/python" -I -m pip list --format=freeze > "$W/$n.installed"
  if ! "$v/bin/python" -I -m pip check > "$W/$n.check"; then
    cat "$W/$n.check"
    [[ $n == libero ]]
    if grep -Eiv '^hf[-_]libero 0\.1\.6 (requires|has requirement) (hydra-core|transformers|einops|thop|wandb|robosuite|bddl)\b' "$W/$n.check"; then exit 1; fi
  fi
  touch "$W/$n.ready"
  flock -u 8
done
"$T/bin/python" -IB assets.py stage "$P/input/EvoRUA-assets-18f" "$W"
echo 'Asset staging complete. Check libero.check before running.'

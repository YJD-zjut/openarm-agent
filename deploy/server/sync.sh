#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/isolate.sh"
rev=${1:?pass full reviewed Git SHA}
[[ $rev =~ ^[a-f0-9]{40}$ ]]
cd "$P/code"
git fetch --no-tags https://github.com/YJD-zjut/openarm-agent.git refs/heads/deploy/evorua-server
git merge-base --is-ancestor "$rev" FETCH_HEAD
dest="$P/releases/$rev"
[[ ! -L "$dest" && ! -L "$dest/prod" ]]
if [[ ! -e "$dest/prod" ]]; then
  mkdir -p "$dest"
  git worktree add --detach "$dest/prod" "$rev"
fi
cd "$dest/prod"
test "$(git rev-parse HEAD)" = "$rev"
test -z "$(git status --porcelain)"
echo "cd $dest/prod/deploy/server"

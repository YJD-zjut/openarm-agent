#!/bin/bash
# Run ONE pre-registered condition. Each service survives a terminal disconnect.
set -euo pipefail
p=$1
commit=$2
case "$3" in S00[3-8]|S01[4-9]|S02[5-9]|S03[0-3]) id=R06$3;; *) exit 2;; esac
unit=evorua-$id
test "$(git rev-parse HEAD)" = "$commit"
test ! -e "runs/g-attempt-$id"
test ! -e "runs/r06-jobs/$id"
test ! -e "runs/$id-launch.log"
systemd-run --user --unit="$unit" --working-directory="$PWD" -p StandardOutput=file:"$PWD/runs/$id-launch.log" -p StandardError=inherit /bin/bash rua_r06/E06.sh "$p" "$commit" "$3"
log=runs/r06-jobs/$id/log
while true; do
  if [[ -s "$log" ]]; then
    root=$(head -1 "$log")
    if [[ "$root" == "$PWD"/runs/* && ${root##*/} =~ ^[a-f0-9]{32}$ ]] && compgen -G "$root/????????????????????????????????.jsonl" >/dev/null; then
        ledger=("$root"/????????????????????????????????.jsonl)
        if [[ -s "${ledger[0]}" ]];then break;fi
    fi
  fi
  systemctl --user is-active --quiet "$unit" || { echo 'Check original writer and logs. No restart.';exit 1; }
  sleep .1
done
echo "$root"
systemd-run --user --unit="$unit-feed" --working-directory="$PWD" /usr/bin/env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor "$p" -m rua_r06.stream "runs/${root##*/}" "runs/$id-shadow.jsonl"
systemd-run --user --unit="$unit-post" --working-directory="$PWD" -p StandardOutput=file:"$PWD/runs/$id-post.log" -p StandardError=inherit /bin/bash rua_r06/archive_signal.sh "$id" "$p"

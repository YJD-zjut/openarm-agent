#!/bin/bash
set -euo pipefail
umask 077
root=$1
cd "$(dirname "$0")"
exec >>"$root/status" 2>&1
seal(){
 rc=$?
 echo "$rc" > "$root/exit-code"
 echo "$(date -Is) exit $rc"
 (cd "$root"; find . -type f ! -name SHA256SUMS -print0|sort -z|xargs -0 sha256sum >SHA256SUMS)
}
trap seal EXIT
phase(){
 local tag=$1;shift
 echo "$(date -Is) waiting $tag"
 /usr/bin/time -v -o "$root/$tag.cost" bash a31.sh "$root" "$@" >"$root/$tag.log" 2>&1 || return 1
 echo "$(date -Is) done $tag"
}
phase setup prepare
repeat(){
 phase "$1"1 "$1" 1 && phase "$1"2 "$1" 2
}
repeat base & b=$!
repeat local & l=$!
rc=0
wait "$b" || rc=1
wait "$l" || rc=1
exit "$rc"

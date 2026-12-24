#!/bin/bash
# Passive archiving only. Never launches the next experiment.
set -eu
unit=$1
shift
while systemctl --user is-active --quiet "$unit"; do sleep 5; done
while systemctl --user is-active --quiet "$unit-feed"; do sleep 1; done
exec /bin/bash rua_r06/finish.sh "$@"

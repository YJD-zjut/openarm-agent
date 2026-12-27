set -euo pipefail
export P=$1
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor OPENARM_SIM_ROOT=$(realpath ../../..);
export MUJOCO_GL=egl
exec 9>>../../r02-int/simulation/runs/g2-jobs/writer.lock
flock -n 9
test "$(git rev-parse HEAD)" = "$2"
git diff --quiet HEAD -- '*.py'
for tag in R07H101 R07H102;do
 "$P" -m rua_r07b.history_pair "$tag"
done
for tag in R07D101 R07D102;do
 test ! -e runs/"$tag.log"
 "$P" -u -m rua_r07b.fork "$tag" > runs/"$tag.log"
 cat runs/"$tag.log"
done

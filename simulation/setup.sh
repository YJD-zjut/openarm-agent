#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export OPENARM_SIM_ROOT="$(realpath -m "${OPENARM_SIM_ROOT:-.external}")"
ws="$OPENARM_SIM_ROOT"
mkdir -p "$ws"
fetch_asset(){
  if [ ! -e "$ws/$1" ]; then
    git init -q "$ws/$1"
    git -C "$ws/$1" fetch --depth 1 "https://github.com/enactic/$2.git" "$3"
    git -C "$ws/$1" checkout --detach FETCH_HEAD
  fi
  test "$(git -C "$ws/$1" rev-parse HEAD)" = "$3"
}
fetch_asset assets openarm_mujoco e7deadedb4efab16f7ae9dae0261bcefc726ae6e
fetch_asset legacy openarm_description e1e52ce9853650346c0ce047dd371a7fefcbf284
if [ ! -x "$ws/env/bin/python" ]; then /usr/bin/python3 -m venv --without-pip "$ws/env"; fi
if [ -n "${PIP_PYTHON:-}" ]; then
  env -u PYTHONPATH "$PIP_PYTHON" -m pip --python "$ws/env" install -r requirements.txt
else
  "$ws/env/bin/python" -m ensurepip
  "$ws/env/bin/python" -m pip install -r requirements.txt
fi
here="$PWD"
cd "$ws"
mkdir -p local/share/ament_index/resource_index/packages
touch local/share/ament_index/resource_index/packages/openarm_description
if [ ! -e local/share/openarm_description ]; then ln -s "$ws/legacy" local/share/openarm_description; fi
test "$(realpath local/share/openarm_description)" = "$ws/legacy"
# Resolve package:// only during XML expansion. Never launch ROS.
PYTHONPATH="/opt/ros/humble/lib/python3.10/site-packages:${PYTHONPATH:-}" AMENT_PREFIX_PATH="$ws/local:${AMENT_PREFIX_PATH:-}" env/bin/xacro legacy/urdf/robot/v10.urdf.xacro bimanual:=true >v10.urdf
env/bin/python "$here/build_urdf.py"
sha256sum stock.urdf

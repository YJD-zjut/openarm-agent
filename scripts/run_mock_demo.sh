#!/usr/bin/env bash
set -euo pipefail

cd /home/yjd/openarm_skill_graph_demo
python src/main.py --instruction "把红色方块放进蓝色盒子" --mock

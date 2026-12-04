# OpenArm Skill Graph Demo

Independent project scaffold for the new OpenArm paper demo.

Recommended environment:

```bash
conda activate lerobot-py312
cd /home/yjd/openarm_skill_graph_demo
```

This project is intentionally separate from:

- `/home/yjd/openarm_ws`
- `/home/yjd/robot_ws`
- `/home/yjd/openarm_ws/src/lerobot`

Use those repos as dependencies or reference assets, not as the main codebase.

## Current Scope

Phase 1:

- language task parsing
- constrained skill-graph planning
- pluggable executor interface
- mock / scripted execution
- failure localization skeleton

Later phases:

- OpenArm real robot client
- replay executor
- ACT executor
- visual perception and evaluator improvements

## Layout

- `config/`: skill graph and runtime configs
- `src/`: main source tree
- `scripts/`: entry-point shell wrappers
- `tests/`: lightweight checks
- `raw_data/`, `datasets/`, `results/`: experiment assets

## Quick Start

```bash
python src/main.py --instruction "把红色方块放进蓝色盒子" --mock
```

Dry-run real path:

```bash
python src/main.py --instruction "把红色方块放进蓝色盒子" --real
```

Real execution:

```bash
python src/main.py --instruction "把红色方块放进蓝色盒子" --real --execute-real
```

`--real` only logs the ROS-side commands by default. This is intentional for safety.

Recommended first real-robot checks:

```bash
python src/main.py --instruction "把红色方块放进蓝色盒子" --real
python src/main.py --instruction "把红色方块放进蓝色盒子" --real --execute-real --stop-after move_to_object
python src/main.py --instruction "把红色方块放进蓝色盒子" --real --execute-real --stop-after grasp_object
```

To continue a partially executed task without forcing the robot back through the startup ready pose, use `--start-from`:

```bash
python src/main.py --demo_task pick_and_lift_red_block --mode real --execute-real --start-from lift_object --stop-after lift_object
```

`ready_pose` is treated as a startup safety preflight. It is checked when a task starts from the beginning, but skipped when explicitly resuming from a later skill with `--start-from`.

Before `--execute-real`, update the manual object and target poses in:

- `config/robot_config.yaml`

## Integration Notes

- Real robot control should call into `/home/yjd/openarm_ws`
- MuJoCo and Joy-Con references live in `/home/yjd/robot_ws`
- LeRobot dataset conversion / ACT training can be added later via `/home/yjd/openarm_ws/src/lerobot`

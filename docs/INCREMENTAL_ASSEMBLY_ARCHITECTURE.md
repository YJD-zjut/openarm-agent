# Incremental Dual-Arm Assembly Architecture

本文档记录当前在 Stage4 基础上新增的增量式装配架构。目标是支持多 20 mm block 连续装配，而不是端到端 VLA 控制完整任务。

## 分层边界

```text
Natural Language Task
  -> VLM / rule fallback task understanding
  -> AssemblyTaskGoal
  -> AssemblyState / AssemblyGraph
  -> incremental skill planning
  -> perception + geometry + existing executors
  -> Local VLA connector insertion
  -> verify_connection
  -> update_assembly_state
```

当前实现只落地前半段纯逻辑层和 mock/dry-run 支撑；真实执行仍沿用已有 Stage4 executor 和安全边界。

## 新增模块

Assembly Graph:

```text
src/assembly/
  connector.py
  assembly_graph.py
  assembly_state.py
```

Connector geometry:

```text
config/connector_templates.yaml
src/perception/connector_pose.py
```

Incremental skill logic:

```text
src/skills/
  parse_task.py
  select_next_connector.py
  select_support_block.py
  update_assembly_state.py
  incremental_assembly_planner.py
```

Dry-run entry:

```text
scripts/plan_incremental_assembly.py
```

## Assembly Graph Schema

每个 block 是一个 node：

```json
{
  "block_id": "B",
  "color": null,
  "pose": null,
  "connectors": {
    "peg": {"connector_type": "peg", "occupied": false},
    "bottom_hole": {"connector_type": "hole", "occupied": true},
    "left_hole": {"connector_type": "hole", "occupied": false},
    "right_hole": {"connector_type": "hole", "occupied": false}
  },
  "in_assembly": true,
  "assembly_id": "assembly_1"
}
```

每次成功插接生成 edge：

```json
{
  "source_block": "C",
  "source_connector": "bottom_hole",
  "target_block": "B",
  "target_connector": "peg",
  "confidence": 1.0,
  "verified": true
}
```

## Cross Task Example

输入：

```text
搭建一个十字架
```

当前 rule fallback 目标：

```text
C.bottom_hole -> B.peg
A.peg -> B.left_hole
D.peg -> B.right_hole
E.peg -> B.bottom_hole
```

每一步成功后都会更新 Assembly Graph。第二步开始，`B` 和已连接 block 被视为同一个 assembly，planner 会选择支撑 block 并规划 `grasp_block_in_assembly`。

## 当前 Skill Boundary

当前 planner 输出的增量 skill 边界：

```text
detect_block
estimate_connector_pose
grasp_single_block / grasp_block_in_assembly
grasp_face_selector
orient_source_block
move_to_pre_contact
local_connector_insertion
verify_connection
update_assembly_state
```

其中 `local_connector_insertion` 是后续 Local VLA 的唯一控制边界。VLA 不负责完整任务，只输出 connector-level 小位移和小角度修正。

## 验证命令

```bash
PYTHONPATH=src /usr/bin/python3 scripts/plan_incremental_assembly.py \
  --instruction '搭建一个十字架' \
  --simulate-all
```

测试：

```bash
PYTHONPATH=src PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /usr/bin/python3 -m pytest -q \
  tests/test_incremental_assembly.py tests/test_stage4_demo.py tests/test_stage4_dual_arm.py
```

## 下一步

- 将 `AssemblyState` 接入 Stage4 run logger。
- 将现有 6D pose / pointcloud 输出写入 `BlockNode.pose`。
- 实现 `estimate_connector_pose` executor adapter。
- 做 connector pose overlay / dry-run 可视化。
- 定义 Local VLA dataset schema 和 pre-contact demonstration 采集入口。

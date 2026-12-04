import numpy as np
import pytest

from assembly.assembly_graph import AssemblyGraph
from assembly.assembly_state import AssemblyState
from perception.connector_pose import ConnectorTemplateLibrary
from skills.grasp_block_in_assembly import plan_grasp_block_in_assembly
from skills.grasp_face_selector import best_grasp_face, select_grasp_faces
from skills.incremental_assembly_planner import plan_next_increment
from skills.parse_task import parse_assembly_task
from skills.select_next_connector import select_next_connector
from skills.select_support_block import select_support_block
from skills.update_assembly_state import update_assembly_state
from skills.estimate_connector_pose import estimate_connector_pose


def make_cross_state():
    goal = parse_assembly_task("搭建一个十字架")
    graph = AssemblyGraph()
    for block_id in ["A", "B", "C", "D", "E"]:
        graph.add_block(block_id)
    return goal, AssemblyState(graph=graph, root_block=goal.root_block)


def test_parse_cross_goal():
    goal = parse_assembly_task("build a cross")
    assert goal.root_block == "B"
    assert [item.to_dict() for item in goal.connections] == [
        {"source_block": "C", "source_connector": "bottom_hole", "target_block": "B", "target_connector": "peg"},
        {"source_block": "A", "source_connector": "peg", "target_block": "B", "target_connector": "left_hole"},
        {"source_block": "D", "source_connector": "peg", "target_block": "B", "target_connector": "right_hole"},
        {"source_block": "E", "source_connector": "peg", "target_block": "B", "target_connector": "bottom_hole"},
    ]


def test_parse_l_subassembly_goal():
    goal = parse_assembly_task("构建L子装配体")
    assert goal.task_type == "l_subassembly"
    assert goal.root_block == "B"
    assert [item.to_dict() for item in goal.connections] == [
        {"source_block": "C", "source_connector": "bottom_hole", "target_block": "B", "target_connector": "peg"},
        {"source_block": "D", "source_connector": "peg", "target_block": "B", "target_connector": "right_hole"},
    ]


def test_incremental_state_update_selects_next_connector():
    goal, state = make_cross_state()
    first = select_next_connector(goal, state)
    assert first.source_block == "C"
    update_assembly_state(state, first, confidence=0.98)
    assert state.graph.is_connected("C", "bottom_hole", "B", "peg")
    assert state.graph.get_block("B").in_assembly
    assert state.graph.get_block("C").in_assembly
    second = select_next_connector(goal, state)
    assert second.source_block == "A"
    assert second.target_connector == "left_hole"


def test_support_block_prefers_target_block_in_existing_assembly():
    goal, state = make_cross_state()
    update_assembly_state(state, goal.connections[0], confidence=1.0)
    selection = select_support_block(state, goal.connections[2])
    assert selection.support_block == "B"
    assert selection.score > 0.0


def test_next_increment_plan_contains_local_vla_boundary():
    goal, state = make_cross_state()
    update_assembly_state(state, goal.connections[0], confidence=1.0)
    steps = plan_next_increment(goal, state)
    skills = [step.skill for step in steps]
    assert "grasp_block_in_assembly" in skills
    assert skills[-3:] == ["local_connector_insertion", "verify_connection", "update_assembly_state"]


def test_l_subassembly_second_step_grasps_support_block_in_assembly():
    goal = parse_assembly_task("L-shape subassembly")
    graph = AssemblyGraph()
    for block_id in ["B", "C", "D"]:
        graph.add_block(block_id)
    state = AssemblyState(graph=graph, root_block=goal.root_block)
    update_assembly_state(state, goal.connections[0], confidence=1.0)

    second = select_next_connector(goal, state)
    assert second.source_block == "D"
    assert second.target_block == "B"
    support = select_support_block(state, second)
    assert support.support_block == "B"

    steps = plan_next_increment(goal, state)
    support_grasps = [
        step for step in steps
        if step.skill == "grasp_block_in_assembly" and step.args["arm"] == "left"
    ]
    assert support_grasps
    assert support_grasps[0].args["support_block"] == "B"
    assert support_grasps[0].args["avoid_connector"] == "right_hole"


def test_grasp_block_in_assembly_avoids_next_connector():
    goal = parse_assembly_task("完整的子装配体L")
    graph = AssemblyGraph()
    for block_id in ["B", "C", "D"]:
        graph.add_block(block_id)
    state = AssemblyState(graph=graph, root_block=goal.root_block)
    update_assembly_state(state, goal.connections[0], confidence=1.0)

    plan = plan_grasp_block_in_assembly(
        state,
        support_block="B",
        avoid_connector="right_hole",
        arm="left",
    )
    assert plan.support_block == "B"
    assert plan.avoid_connector == "right_hole"
    assert plan.approach_connector != "right_hole"
    assert plan.approach_connector == "left_hole"


def test_initial_target_block_grasp_face_avoids_target_hole():
    T = np.eye(4)
    best = best_grasp_face(
        block_id="B",
        T_world_block=T,
        avoid_connectors=["peg"],
        arm="left",
    )
    assert best.face != "peg"
    assert best.T_world_grasp.shape == (4, 4)
    assert np.allclose(best.T_world_grasp[3], [0.0, 0.0, 0.0, 1.0])


def test_connector_estimation_requires_detected_block_poses():
    goal, state = make_cross_state()
    state.graph.get_block("B").pose = np.eye(4).tolist()
    with pytest.raises(ValueError, match="Both blocks"):
        estimate_connector_pose(
            state,
            source_block="C",
            source_connector="bottom_hole",
            target_block="B",
            target_connector="peg",
        )


def test_initial_source_block_grasp_face_keeps_peg_available():
    T = np.eye(4)
    candidates = select_grasp_faces(
        block_id="C",
        T_world_block=T,
        avoid_connectors=["bottom_hole"],
        arm="right",
    )
    assert candidates
    assert candidates[0].face != "bottom_hole"
    assert "bottom_hole" not in candidates[0].blocked_connectors


def test_connector_template_pose_transforms_local_connector():
    templates = ConnectorTemplateLibrary.from_yaml(__import__("pathlib").Path("config/connector_templates.yaml"))
    T = np.eye(4)
    T[:3, 3] = [0.1, 0.2, 0.3]
    peg = templates.connector_pose("block_20mm", "peg", T)
    right_hole = templates.connector_pose("block_20mm", "right_hole", T)
    assert np.allclose(peg.T_world_connector[:3, 3], [0.1, 0.2, 0.312])
    assert np.allclose(peg.axis_world, [0.0, 0.0, 1.0])
    assert np.allclose(right_hole.T_world_connector[:3, 3], [0.11, 0.2, 0.3])

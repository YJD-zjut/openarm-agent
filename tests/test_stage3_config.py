from pathlib import Path

import yaml


def load_yaml(name: str):
    repo = Path(__file__).resolve().parents[1]
    with (repo / "config" / name).open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def test_pick_and_lift_demo_task_exists():
    demo_cfg = load_yaml("demo_tasks.yaml")
    assert "pick_and_lift_red_block" in demo_cfg["demo_tasks"]
    demo = demo_cfg["demo_tasks"]["pick_and_lift_red_block"]
    assert demo["task_type"] == "pick_and_lift"
    assert demo["target_name"] is None


def test_pick_and_lift_task_template_exists():
    task_cfg = load_yaml("task_templates.yaml")
    assert "pick_and_lift" in task_cfg["task_templates"]
    sequence = task_cfg["task_templates"]["pick_and_lift"]["skill_sequence"]
    assert "place_object" not in sequence
    assert sequence == [
        "detect_object",
        "move_to_object",
        "grasp_object",
        "lift_object",
        "verify_success",
    ]


def test_red_block_exists_in_objects_yaml():
    object_cfg = load_yaml("objects.yaml")
    assert "red_block" in object_cfg["objects"]
    red_block = object_cfg["objects"]["red_block"]
    assert "pose" in red_block
    assert "category" in red_block
    assert "color" in red_block
    assert "size" in red_block


def test_robot_config_has_stage3_grasp_params():
    robot_cfg = load_yaml("robot_config.yaml")["robot"]
    assert "approach_z" in robot_cfg
    assert "grasp_z" in robot_cfg
    assert "lift_z" in robot_cfg

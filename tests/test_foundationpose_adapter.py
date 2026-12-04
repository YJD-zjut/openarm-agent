import json

import numpy as np
import yaml

from perception.foundationpose_adapter import block_pose_in_base, update_block_pose


def test_block_pose_is_transformed_from_camera_to_base(tmp_path):
    result = tmp_path / "pose.json"
    result.write_text(json.dumps({"T_camera_block": np.eye(4).tolist()}), encoding="utf-8")
    calibration = tmp_path / "calibration.yaml"
    calibration.write_text(
        yaml.safe_dump({"calibration": {"T_base_camera": [[1, 0, 0, 0.1], [0, 1, 0, 0.2], [0, 0, 1, 0.3], [0, 0, 0, 1]]}}),
        encoding="utf-8",
    )

    pose = np.asarray(block_pose_in_base(result, calibration))
    np.testing.assert_allclose(pose[:3, 3], [0.1, 0.2, 0.3])


def test_update_block_pose_preserves_graph_node(tmp_path):
    result = tmp_path / "pose.json"
    result.write_text(json.dumps({"T_camera_block": np.eye(4).tolist()}), encoding="utf-8")
    calibration = tmp_path / "calibration.yaml"
    calibration.write_text(yaml.safe_dump({"T_base_camera": np.eye(4).tolist()}), encoding="utf-8")

    class Graph:
        def __init__(self):
            self.nodes = {}

        def add_block(self, block_id, **kwargs):
            self.nodes[block_id] = kwargs

        def get_block(self, block_id):
            return self.nodes[block_id]

    graph = Graph()
    node = update_block_pose(graph, "B", result, calibration, color="red")
    assert node["color"] == "red"
    assert node["pose"] == np.eye(4).tolist()

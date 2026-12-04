from pathlib import Path

import numpy as np

from perception.cad_pose_backend import CadPoseResult, RGBDMaskPoseInput


def test_rgbd_mask_pose_input_json_roundtrip(tmp_path: Path):
    package = RGBDMaskPoseInput(
        block="red_block",
        frame_id="camera_color_optical_frame",
        rgb_path=tmp_path / "rgb.png",
        depth_path=tmp_path / "depth.npy",
        mask_path=tmp_path / "mask.png",
        intrinsics={"fx": 600.0, "fy": 601.0, "cx": 320.0, "cy": 240.0},
        mesh_path=tmp_path / "mesh.obj",
        metadata_path=tmp_path / "metadata.json",
        depth_scale=0.001,
    )
    path = tmp_path / "package.json"
    package.write_json(path)

    loaded = RGBDMaskPoseInput.from_dict(__import__("json").loads(path.read_text(encoding="utf-8")))
    assert loaded.block == "red_block"
    assert loaded.mesh_path.name == "mesh.obj"
    assert loaded.intrinsics["fx"] == 600.0
    assert loaded.depth_scale == 0.001


def test_cad_pose_result_from_transform_includes_connectors():
    transform = np.eye(4)
    transform[:3, 3] = [0.1, 0.2, 0.3]

    result = CadPoseResult.from_transform(
        block="red_block",
        frame_id="camera_color_optical_frame",
        backend="foundationpose_external",
        T_camera_block=transform,
        confidence=0.9,
    ).to_dict()

    assert result["backend"] == "foundationpose_external"
    assert result["center_camera_xyz"] == [0.1, 0.2, 0.3]
    assert result["connector_candidates_camera"]["peg"]["face"] == "+z"
    assert set(result["connector_candidates_camera"]["holes"]) == {"-z", "+x", "-x", "+y", "-y"}


def test_cad_pose_result_from_cad_icp_payload():
    payload = {
        "stage": "cad_icp_pose_baseline",
        "block": "red_block",
        "frame_id": "camera_color_optical_frame",
        "icp": {
            "fitness": 0.31,
            "inlier_rmse": 0.0023,
            "threshold_m": 0.004,
            "T_camera_block": np.eye(4).tolist(),
        },
    }

    result = CadPoseResult.from_cad_icp_payload(payload).to_dict()
    assert result["backend"] == "cad_icp"
    assert result["confidence"] == 0.31
    assert result["quality"]["inlier_rmse"] == 0.0023

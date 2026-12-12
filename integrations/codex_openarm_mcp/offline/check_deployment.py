"""Offline station check. Never loads driver code, starts ROS or reads a bus."""
from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET
import yaml

ADAPTER = Path(__file__).resolve().parents[1]
ROOT = ADAPTER.parents[1]


def verify(path, digest):
    path = Path(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Digest mismatch: {path}")


def main():
    workspace = ROOT / "generated/stage3_gripper_measured_start_v2_20261130"
    manifest = json.loads((workspace / "staging/manifest.json").read_text())
    for key in ("config", "library", "gravity_model"):
        verify(manifest[key], manifest[key + "_sha256"])
    for item in manifest["sealed_files"]:
        verify(item["path"], item["sha256"])
    for record in manifest["source_files"]:
        verify(workspace / record["path"], record["sha256"])
    params = yaml.safe_load(Path(manifest["config"]).read_text())["controller_manager"]["ros__parameters"]
    model = ET.fromstring(params["robot_description"])
    if len([p for p in model.iter("param") if p.text == manifest["gravity_model"]]) != 2:
        raise ValueError("Gravity model paths differ from deployment")
    calibration = json.loads((ADAPTER / "working_calibration.json").read_text())
    for name, digest in calibration["source_files_sha256"].items():
        verify(ROOT / name, digest)
    registry = json.loads((ROOT / "config/observation_poses/default.json").read_text())
    verify(ROOT / registry["record"], registry["sha256"])
    pose = json.loads((ROOT / registry["record"]).read_text())
    verify(ROOT / pose["model_path"], pose["model_sha256"])
    print("Static files verified. Hardware state, mounts and authorization unknown.")


if __name__ == "__main__":
    main()

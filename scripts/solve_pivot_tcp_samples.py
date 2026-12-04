#!/usr/bin/env python3
from __future__ import annotations

import argparse, json, subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.spatial.transform import Rotation

def mat_xyz_rpy(xyz, rpy):
    T = np.eye(4)
    T[:3, :3] = Rotation.from_euler("xyz", rpy).as_matrix()
    T[:3, 3] = xyz
    return T

def mat_axis(axis, angle):
    T = np.eye(4)
    T[:3, :3] = Rotation.from_rotvec(np.asarray(axis) / np.linalg.norm(axis) * angle).as_matrix()
    return T

def build_chain(root, base, target):
    child_to_joint = {
        j.find("child").attrib["link"]: j
        for j in root.findall("joint")
        if j.find("child") is not None and j.find("parent") is not None
    }
    chain = []
    current = target
    while current != base:
        joint = child_to_joint[current]
        chain.append(joint)
        current = joint.find("parent").attrib["link"]
    return list(reversed(chain))

def fk(chain, joints):
    T = np.eye(4)
    for joint in chain:
        origin = joint.find("origin")
        xyz = np.fromstring(origin.attrib.get("xyz", "0 0 0"), sep=" ") if origin is not None else np.zeros(3)
        rpy = np.fromstring(origin.attrib.get("rpy", "0 0 0"), sep=" ") if origin is not None else np.zeros(3)
        T = T @ mat_xyz_rpy(xyz, rpy)
        if joint.attrib["type"] in ("revolute", "continuous"):
            axis_node = joint.find("axis")
            axis = np.fromstring(axis_node.attrib.get("xyz", "0 0 1"), sep=" ") if axis_node is not None else np.array([0., 0., 1.])
            T = T @ mat_axis(axis, joints[joint.attrib["name"]])
    return T

def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("samples", type=Path, nargs="+")
    p.add_argument("--target-link", default="openarm_right_hand")
    p.add_argument("--urdf", type=Path, required=True)
    p.add_argument("--reject-mm", type=float, default=0.0)
    args = p.parse_args()
    payloads = [json.loads(path.read_text()) for path in args.samples]
    samples = [sample for payload in payloads for sample in payload["samples"]]
    robot = ET.fromstring(args.urdf.read_text(encoding="utf-8"))
    chain = build_chain(robot, "openarm_body_link0", args.target_link)
    names = [f"openarm_right_joint{i}" for i in range(1, 8)]
    def solve(active):
        As, bs, transforms = [], [], []
        for sample in active:
            q = np.array([sample["joints_rad"][f"joint_{i}"] for i in range(1, 8)])
            T = fk(chain, dict(zip(names, q)))
            transforms.append(T)
            As.append(np.hstack((T[:3, :3], -np.eye(3))))
            bs.append(-T[:3, 3])
        x, *_ = np.linalg.lstsq(np.vstack(As), np.concatenate(bs), rcond=None)
        p_hand, fixed = x[:3], x[3:]
        residuals = [float(np.linalg.norm(T[:3, :3] @ p_hand + T[:3, 3] - fixed)) for T in transforms]
        return p_hand, fixed, residuals

    active = list(samples)
    rejected = []
    for _ in range(2):
        p_hand, fixed, residuals = solve(active)
        if args.reject_mm <= 0 or max(residuals) * 1000 <= args.reject_mm or len(active) <= 6:
            break
        worst = int(np.argmax(residuals))
        rejected.append((active[worst].get("index"), residuals[worst] * 1000))
        active.pop(worst)
    p_hand, fixed, residuals = solve(active)
    print(f"target_link={args.target_link}")
    print("hand_to_pivot_m=", np.round(p_hand, 6).tolist())
    print("pivot_in_base_m=", np.round(fixed, 6).tolist())
    print(f"rms_residual_mm={np.sqrt(np.mean(np.square(residuals))) * 1000:.2f}")
    print(f"max_residual_mm={max(residuals) * 1000:.2f}")
    print("residuals_mm=", [round(value * 1000, 2) for value in residuals])
    if rejected:
        print("rejected=", [(index, round(error, 2)) for index, error in rejected])
    print("status=usable" if max(residuals) <= 0.005 else "status=RECOLLECT")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

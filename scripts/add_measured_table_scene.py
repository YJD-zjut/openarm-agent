#!/usr/bin/env python3
"""Add a MoveIt table box whose top follows the measured workspace plane."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]


def box_from_plane(plane: dict, *, length: float, width: float, height: float,
                   front_x: float, center_y: float, margin: float) -> dict:
    normal = np.asarray(plane["normal"], dtype=float)
    normal /= np.linalg.norm(normal)
    if normal[2] < 0:
        normal = -normal
        offset = -float(plane["offset_d"])
    else:
        offset = float(plane["offset_d"])
    if normal[2] < .9 or min(length, width, height) <= 0 or not 0 <= margin <= .02:
        raise ValueError("invalid measured table plane or collision-box dimensions")
    x_axis = np.array([1., 0., 0.])
    x_axis -= np.dot(x_axis, normal) * normal
    x_axis /= np.linalg.norm(x_axis)
    y_axis = np.cross(normal, x_axis)
    rotation = np.column_stack((x_axis, y_axis, normal))
    x_center = front_x + length / 2.
    z_top = (-offset + margin - normal[0] * x_center - normal[1] * center_y) / normal[2]
    top_center = np.array([x_center, center_y, z_top])
    box_center = top_center - normal * (height / 2.)
    return {"center_xyz": box_center.tolist(), "rotation": rotation.tolist(),
            "dimensions_xyz": [length, width, height], "top_margin_m": margin,
            "plane_normal": normal.tolist(), "plane_offset_d": offset}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calibration", type=Path, default=REPO_ROOT / "config" / "calibration.yaml")
    parser.add_argument("--length", type=float, default=.75)
    parser.add_argument("--width", type=float, default=.90)
    parser.add_argument("--height", type=float, default=.31)
    parser.add_argument("--front-x", type=float, default=.08)
    parser.add_argument("--center-y", type=float, default=0.)
    parser.add_argument("--margin", type=float, default=.005)
    parser.add_argument("--object-id", default="front_table")
    parser.add_argument("--execute", action="store_true", help="Apply to the running MoveIt scene")
    args = parser.parse_args()
    calibration = yaml.safe_load(args.calibration.read_text())
    box = box_from_plane(calibration["eye_to_hand"]["workspace_plane"],
                         length=args.length, width=args.width, height=args.height,
                         front_x=args.front_x, center_y=args.center_y, margin=args.margin)
    print(json.dumps({"object_id": args.object_id, **box, "applied": args.execute}))
    if not args.execute:
        return 0

    import rclpy
    from geometry_msgs.msg import Pose
    from moveit_msgs.msg import CollisionObject, PlanningScene
    from moveit_msgs.srv import ApplyPlanningScene
    from rclpy.node import Node
    from scipy.spatial.transform import Rotation
    from shape_msgs.msg import SolidPrimitive

    rclpy.init()
    node = Node("add_measured_table_scene")
    try:
        client = node.create_client(ApplyPlanningScene, "/apply_planning_scene")
        if not client.wait_for_service(timeout_sec=10.):
            raise RuntimeError("MoveIt /apply_planning_scene unavailable")
        collision = CollisionObject()
        collision.id = args.object_id
        collision.header.frame_id = "openarm_body_link0"
        collision.operation = CollisionObject.ADD
        primitive = SolidPrimitive()
        primitive.type = SolidPrimitive.BOX
        primitive.dimensions = box["dimensions_xyz"]
        pose = Pose()
        pose.position.x, pose.position.y, pose.position.z = box["center_xyz"]
        quat = Rotation.from_matrix(np.asarray(box["rotation"])).as_quat()
        pose.orientation.x, pose.orientation.y, pose.orientation.z, pose.orientation.w = map(float, quat)
        collision.primitives.append(primitive)
        collision.primitive_poses.append(pose)
        scene = PlanningScene()
        scene.is_diff = True
        scene.world.collision_objects.append(collision)
        request = ApplyPlanningScene.Request()
        request.scene = scene
        future = client.call_async(request)
        rclpy.spin_until_future_complete(node, future, timeout_sec=10.)
        if not future.done() or future.result() is None or not future.result().success:
            raise RuntimeError("MoveIt rejected measured table collision box")
        return 0
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())

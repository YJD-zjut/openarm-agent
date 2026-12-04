from __future__ import annotations

from copy import deepcopy

from robot.openarm_client import OpenArmClient


class DualArmManager:
    def __init__(self, robot_cfg: dict, dual_arm_cfg: dict, logger):
        self.logger = logger
        self.robot_cfg = robot_cfg
        self.dual_arm_cfg = dual_arm_cfg
        self.arms_cfg = dual_arm_cfg.get("arms", {})
        self.active_manipulation_arm = self.arms_cfg.get("active_manipulation_arm", "right")
        self.stabilization_arm = self.arms_cfg.get("stabilization_arm", "left")
        self.clients = {
            "right": OpenArmClient(self._arm_config("right"), logger),
            "left": OpenArmClient(self._arm_config("left"), logger),
        }

    def _arm_config(self, arm: str) -> dict:
        cfg = deepcopy(self.robot_cfg)
        cfg["arm_side"] = arm
        cfg.setdefault("safety", {})
        ready_pose_name = self.arms_cfg.get(arm, {}).get("ready_pose_name")
        if ready_pose_name:
            cfg["safety"]["ready_pose_name"] = ready_pose_name
        cfg["moveit_ready_side"] = arm
        return cfg

    def connect(self) -> None:
        for client in self.clients.values():
            client.connect()

    def disconnect(self) -> None:
        for client in self.clients.values():
            client.disconnect()

    def preflight_check(self, dry_run: bool = False):
        results = {}
        for arm, client in self.clients.items():
            ok, target, error = client.preflight_check(dry_run=dry_run)
            results[arm] = {"ok": ok, "target": target, "error": error}
            if not ok:
                return False, {"arm": arm, **(target or {})}, error
        return True, results, None

    def move_to_pose_xyz(self, arm: str, x: float, y: float, z: float, note: str) -> None:
        self.clients[arm].move_to_pose_xyz(x, y, z, note=note)

    def open_gripper(self, arm: str, note: str = "open gripper") -> None:
        self.clients[arm].open_gripper(note=note)

    def close_gripper(self, arm: str, note: str = "close gripper") -> None:
        self.clients[arm].close_gripper(note=note)

    def go_to_ready(self, arm: str) -> None:
        self.clients[arm].go_to_ready()

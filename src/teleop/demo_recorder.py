from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from scipy.spatial.transform import Rotation


def pose6(pose: np.ndarray) -> list[float]:
    matrix = np.asarray(pose, dtype=np.float64)
    return np.concatenate(
        [matrix[:3, 3], Rotation.from_matrix(matrix[:3, :3]).as_rotvec()]
    ).tolist()


class DemoRecorder:
    """Synchronized command-label episode buffer; image paths are attached per sample."""

    def __init__(self, output_dir: Path) -> None:
        self.output_dir = Path(output_dir)
        self.episode_id: str | None = None
        self.samples: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []
        self.pending: dict[str, Any] | None = None

    def begin(self, episode_id: str, metadata: dict[str, Any]) -> None:
        if self.episode_id is not None:
            raise RuntimeError("an episode is already open")
        self.episode_id = episode_id
        self.samples = []
        self.events = [{"event": "episode_start", **metadata}]
        self.pending = None

    def add_event(self, name: str, timestamp: float, **metadata: Any) -> None:
        if self.episode_id is not None:
            self.events.append({"event": name, "timestamp": timestamp, **metadata})

    def add_sample(
        self,
        *,
        timestamp: float,
        leader_pose: np.ndarray,
        right_actual_pose: np.ndarray,
        right_command_pose: np.ndarray,
        right_joint_positions: np.ndarray,
        right_joint_velocities: np.ndarray | None,
        right_gripper_state: float | None,
        action_delta_tcp: np.ndarray,
        teleop_mode: str,
        clutch_state: bool,
        wrist_image_path: str | None,
        goal: dict[str, Any],
        status: str,
    ) -> None:
        if self.episode_id is None:
            return
        self.samples.append(
            {
                "episode_id": self.episode_id,
                "timestamp": float(timestamp),
                "wrist_image_path": wrist_image_path,
                "leader_tcp_debug": pose6(leader_pose),
                "right_actual_tcp": pose6(right_actual_pose),
                "right_command_tcp": pose6(right_command_pose),
                "right_joint_positions": np.asarray(right_joint_positions).tolist(),
                "right_joint_velocities": None
                if right_joint_velocities is None
                else np.asarray(right_joint_velocities).tolist(),
                "right_gripper_state": right_gripper_state,
                "action_delta_tcp": np.asarray(action_delta_tcp, dtype=np.float64).tolist(),
                "action_semantics": "command_t_to_command_t_plus_1_spatial_tcp_delta_xyz_rotvec",
                "teleop_mode": teleop_mode,
                "clutch_state": bool(clutch_state),
                "goal": goal,
                "status": status,
            }
        )

    def capture_observation(self, **observation: Any) -> None:
        if self.episode_id is None:
            return
        self.pending = observation

    def label_pending(self, action_delta_tcp: np.ndarray) -> None:
        if self.pending is None:
            return
        sample = dict(self.pending)
        sample["action_delta_tcp"] = np.asarray(action_delta_tcp, dtype=np.float64).tolist()
        sample["action_semantics"] = "observation_t_to_command_t_plus_1_spatial_tcp_delta_xyz_rotvec"
        self.samples.append(sample)
        self.pending = None

    def discard_pending(self) -> None:
        self.pending = None

    def finish(self, outcome: str, timestamp: float) -> Path:
        if self.episode_id is None:
            raise RuntimeError("no open episode")
        episode_id = self.episode_id
        self.events.append({"event": "episode_end", "timestamp": timestamp, "outcome": outcome})
        self.pending = None
        self.output_dir.mkdir(parents=True, exist_ok=True)
        path = self.output_dir / f"{episode_id}.json"
        payload = {
            "episode_id": episode_id,
            "outcome": outcome,
            "events": self.events,
            "samples": self.samples,
        }
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        self.episode_id = None
        return path

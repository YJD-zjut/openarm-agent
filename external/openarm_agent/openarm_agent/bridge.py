"""Transport contract reserved for the lab-side gateway."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from .schemas import Skill


@dataclass(frozen=True)
class SkillRequest:
    request_id: str
    skill: Skill
    target_id: str
    parameters: dict
    constraints: dict
    expected_revision: str


@dataclass(frozen=True)
class RobotSnapshot:
    revision: str
    captured_at: datetime
    robot_state: dict
    images: dict[str, bytes]
    detections: list[dict]
    camera_id: str | None = None
    tcp_fk: dict | None = None
    # Same-response aligned depth, raw little-endian float32 metres. Never put
    # these bytes in the VLM text prompt; metadata lives in robot_state['rgbd'].
    depth_images: dict[str, bytes] = field(default_factory=dict)


@dataclass(frozen=True)
class SkillStatus:
    request_id: str
    status: str
    revision: str
    timestamp: datetime
    success: bool | None
    error: str | None


class RobotBridge(Protocol):
    def observe(self, *, timeout: float) -> RobotSnapshot: ...

    def submit(self, request: SkillRequest, *, timeout: float) -> SkillStatus: ...

    def status(self, request_id: str, *, timeout: float) -> SkillStatus: ...

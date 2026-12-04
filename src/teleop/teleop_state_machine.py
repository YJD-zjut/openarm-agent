from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class TeleopState(str, Enum):
    IDLE = "IDLE"
    ARMED = "ARMED"
    TELEOP = "TELEOP"
    PAUSED = "PAUSED/FROZEN"
    STOPPED = "STOPPED"


@dataclass
class TeleopStateMachine:
    state: TeleopState = TeleopState.IDLE
    mode: str = "normal"
    clutch_active: bool = False
    episode_id: str | None = None
    events: list[dict[str, Any]] = field(default_factory=list)

    def _event(self, name: str, **data: Any) -> None:
        self.events.append({"event": name, **data})

    def start_episode(self, episode_id: str) -> None:
        if self.state != TeleopState.IDLE:
            raise RuntimeError(f"cannot start episode from {self.state.value}")
        self.episode_id = episode_id
        self.mode = "normal"
        self.clutch_active = False
        self.state = TeleopState.ARMED
        self._event("episode_start", episode_id=episode_id)

    def toggle_teleop(self) -> None:
        if self.state == TeleopState.ARMED:
            self.state = TeleopState.TELEOP
            self._event("teleop_enabled")
        elif self.state == TeleopState.TELEOP:
            self.state = TeleopState.PAUSED
            self._event("teleop_frozen")
        elif self.state == TeleopState.PAUSED and not self.clutch_active:
            self.state = TeleopState.TELEOP
            self._event("teleop_resumed")
        else:
            raise RuntimeError(f"cannot toggle teleop from {self.state.value}")

    def begin_clutch(self) -> None:
        if self.state != TeleopState.TELEOP:
            raise RuntimeError("clutch can start only during teleop")
        self.clutch_active = True
        self.state = TeleopState.PAUSED
        self._event("clutch_begin")

    def finish_clutch(self) -> None:
        if self.state != TeleopState.PAUSED or not self.clutch_active:
            raise RuntimeError("no active clutch to finish")
        self.clutch_active = False
        self.state = TeleopState.TELEOP
        self._event("clutch_recenter")

    def change_mode(self) -> str:
        self.mode = "fine" if self.mode == "normal" else "normal"
        self._event("mode_change", mode=self.mode)
        return self.mode

    def end_episode(self, outcome: str = "success") -> None:
        if self.state in {TeleopState.IDLE, TeleopState.STOPPED}:
            raise RuntimeError(f"cannot end episode from {self.state.value}")
        self._event("episode_end", episode_id=self.episode_id, outcome=outcome)
        self.episode_id = None
        self.clutch_active = False
        self.state = TeleopState.IDLE

    def stop(self) -> None:
        self._event("stop", episode_id=self.episode_id)
        self.clutch_active = False
        self.state = TeleopState.STOPPED

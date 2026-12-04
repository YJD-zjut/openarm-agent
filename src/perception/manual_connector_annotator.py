from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ConnectorAnnotation:
    peg_px: tuple[int, int] | None = None
    socket_px: tuple[int, int] | None = None
    mode: str = "peg"

    def set_mode(self, mode: str) -> None:
        if mode not in {"peg", "socket"}:
            raise ValueError(f"Unknown annotation mode: {mode}")
        self.mode = mode

    def set_point(self, x: int, y: int) -> None:
        point = (int(x), int(y))
        if self.mode == "peg":
            self.peg_px = point
        else:
            self.socket_px = point

    def clear(self) -> None:
        self.peg_px = None
        self.socket_px = None

    def ready(self) -> bool:
        return self.peg_px is not None and self.socket_px is not None

    def error_px(self) -> tuple[int, int] | None:
        if not self.ready():
            return None
        return (
            int(self.peg_px[0] - self.socket_px[0]),
            int(self.peg_px[1] - self.socket_px[1]),
        )

    def as_dict(self) -> dict:
        err = self.error_px()
        return {
            "mode": self.mode,
            "peg_px": list(self.peg_px) if self.peg_px else None,
            "socket_px": list(self.socket_px) if self.socket_px else None,
            "error_px": list(err) if err else None,
        }

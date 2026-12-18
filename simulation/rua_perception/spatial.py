"""Explicit spatial intent values for the isolated RUA body interface.

This is a value/validation layer only.  It never plans, executes, or chooses
an object.  The explicit mode prevents a relative displacement from being
silently serialized as an absolute pose, the ambiguity observed in D27.
"""
from dataclasses import dataclass
from typing import Optional, Tuple


FRAMES = ("base", "tcp")
MODES = ("relative_translation", "absolute_pose")


def _vector(value, size, field):
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise ValueError(field)
    out = tuple(float(x) for x in value)
    if any(x != x or abs(x) == float("inf") for x in out):
        raise ValueError(field)
    return out


@dataclass(frozen=True)
class SpatialIntent:
    mode: str
    frame: str
    snapshot_id: str
    translation_m: Optional[Tuple[float, float, float]] = None
    position_m: Optional[Tuple[float, float, float]] = None
    quaternion_xyzw: Optional[Tuple[float, float, float, float]] = None

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError("mode")
        if self.frame not in FRAMES:
            raise ValueError("frame")
        if not isinstance(self.snapshot_id, str) or not self.snapshot_id:
            raise ValueError("snapshot_id")
        if self.mode == "relative_translation":
            if self.translation_m is None or self.position_m is not None or self.quaternion_xyzw is not None:
                raise ValueError("relative_translation_fields")
            object.__setattr__(self, "translation_m", _vector(self.translation_m, 3, "translation_m"))
        else:
            if self.position_m is None or self.quaternion_xyzw is None or self.translation_m is not None:
                raise ValueError("absolute_pose_fields")
            object.__setattr__(self, "position_m", _vector(self.position_m, 3, "position_m"))
            q = _vector(self.quaternion_xyzw, 4, "quaternion_xyzw")
            norm = sum(x * x for x in q) ** 0.5
            if abs(norm - 1.0) > 1e-5:
                raise ValueError("quaternion_xyzw")
            object.__setattr__(self, "quaternion_xyzw", q)

    def as_tool_value(self):
        """Return an unambiguous serializable value with no execution fields."""
        value = {"mode": self.mode, "frame": self.frame, "snapshot_id": self.snapshot_id, "units": "m"}
        if self.mode == "relative_translation":
            value["translation_m"] = list(self.translation_m)
        else:
            value.update(position_m=list(self.position_m), quaternion_xyzw=list(self.quaternion_xyzw))
        return value

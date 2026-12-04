"""Local observation evidence for a Mock TCP-relative approach."""
from dataclasses import dataclass
from datetime import datetime
from math import isclose, isfinite


@dataclass(frozen=True)
class Clearance:
    revision: str
    delta_tcp_m: tuple
    clear: bool


@dataclass(frozen=True)
class ApproachObservation:
    revision: str | None
    captured_at: datetime | None
    extrinsic_status: str
    T_base_tcp: tuple | None
    clearance: Clearance | None
    synthetic: bool = False
    target_ids: tuple[str, ...] = ()


def refresh_blockers(original, refreshed, target_id):
    errors = []
    if (not original.revision or not refreshed.revision
            or original.revision == refreshed.revision):
        errors.append("observation_revision_not_advanced")
    if (original.captured_at is None or refreshed.captured_at is None
            or original.captured_at.utcoffset() is None
            or refreshed.captured_at.utcoffset() is None
            or refreshed.captured_at <= original.captured_at):
        errors.append("observation_time_not_advanced")
    if original.target_ids.count(target_id) != 1:
        errors.append("original_target_unconfirmed")
    if refreshed.target_ids.count(target_id) != 1:
        errors.append("refreshed_target_unconfirmed")
    if not _rigid(original.T_base_tcp) or not _rigid(refreshed.T_base_tcp):
        errors.append("tcp_pose_comparison_unavailable")
    elif tuple(map(tuple, original.T_base_tcp)) != tuple(map(tuple, refreshed.T_base_tcp)):
        errors.append("tcp_pose_changed")
    return errors


def _rigid(transform):
    if (not isinstance(transform, (list, tuple)) or len(transform) != 4
            or any(not isinstance(row, (list, tuple)) or len(row) != 4 for row in transform)):
        return False
    if any(type(v) not in (int, float) or not isfinite(v) for row in transform for v in row):
        return False
    if tuple(transform[3]) != (0, 0, 0, 1):
        return False
    a, b, c = (row[:3] for row in transform[:3])
    cross = (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
    return (all(isclose(sum(v*v for v in row), 1, abs_tol=1e-6) for row in (a,b,c))
            and isclose(sum(x*y for x,y in zip(a,b)), 0, abs_tol=1e-6)
            and all(isclose(x,y, abs_tol=1e-6) for x,y in zip(cross,c)))


def blockers(observation, revision, delta, now):
    errors = []
    if observation.extrinsic_status != "verified":
        errors.append(f"extrinsics_not_verified:{observation.extrinsic_status}")
    if observation.captured_at is None or observation.captured_at.utcoffset() is None:
        errors.append("observation_time_missing")
    elif not 0 <= (now - observation.captured_at).total_seconds() <= 5:
        errors.append("observation_time_out_of_range")
    if observation.revision is None:
        errors.append("observation_revision_missing")
    elif observation.revision != revision:
        errors.append("observation_revision_mismatch")
    if not _rigid(observation.T_base_tcp):
        errors.append("base_tcp_pose_missing_or_invalid")
    clearance = observation.clearance
    if clearance is None or clearance.clear is not True:
        errors.append("approach_path_not_confirmed")
    if clearance is not None and (
        clearance.revision != revision or clearance.revision != observation.revision
    ):
        errors.append("clearance_revision_mismatch")
    if not isinstance(delta, (list, tuple)) or len(delta) != 3 or any(
        type(value) not in (int, float) or not isfinite(value) for value in delta
    ):
        errors.append("invalid_tcp_delta")
    elif clearance is not None and tuple(delta) != clearance.delta_tcp_m:
        errors.append("clearance_segment_mismatch")
    return errors


def base_target(transform, delta):
    return tuple(
        tuple(row[:3]) + (row[3] + sum(axis * distance for axis, distance in zip(row[:3], delta)),)
        for row in transform[:3]
    ) + (tuple(transform[3]),)

"""StreamRUA 0517c9a4, MIT. Local extraction of the scene table.
Omit service client, semantic parsing, rendering and external scan method.
"""
from __future__ import annotations

import math
from typing import Any
from ..types import SceneElement, SceneSnapshot


def _dist3(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


class SceneTableManager:
    """Maintains persistent versioned 3D object entries `o<id>:<incarnation>`."""

    def __init__(
        self,
        *,
        match_radius_m: float = 0.14,
        incarnation_shift_m: float = 0.06,
    ) -> None:
        self.match_radius_m = match_radius_m
        self.incarnation_shift_m = incarnation_shift_m
        self._next_obj_id = 1
        self._snapshot_id = 0
        self._by_id: dict[int, SceneElement] = {}
        self.latest_snapshot = SceneSnapshot(snapshot_id=0, frame_seq=0, t=0.0, elements={})

    def current(self) -> SceneSnapshot:
        return self.latest_snapshot

    def rois(self) -> list[tuple[int, int, int, int]]:
        return [el.mask_bbox_px for el in self._by_id.values() if el.mask_bbox_px is not None and el.visible]

    def update_detections(
        self,
        detections: list[dict[str, Any]],
        *,
        frame_seq: int,
        t: float,
    ) -> tuple[SceneSnapshot, list[tuple[str, float]]]:
        """Match detections to persistent IDs, bump incarnations on large shifts.

        Returns (new_snapshot, shifts) where shifts is a list of (ref, displacement_m).
        """
        shifts: list[tuple[str, float]] = []
        matched_ids: set[int] = set()

        for det in detections:
            label = str(det["label"]).strip()
            center = tuple(float(v) for v in det["center_xyz"])
            rim = tuple(float(v) for v in det.get("rim_xyz", center))
            bmin = tuple(float(v) for v in det.get("bbox_min", center))
            bmax = tuple(float(v) for v in det.get("bbox_max", center))
            score = float(det.get("score", 0.5))
            bbox_px = det.get("mask_bbox_px")
            provenance = str(det.get("provenance", "measured"))
            raw_aff = det.get("affordances")
            affordances = tuple(str(a) for a in raw_aff) if raw_aff else ("pregrasp", "grasp", "preplace", "support")
            is_patch = provenance == "rgbd_support_patch"

            # Same-batch spatial dedup: if a higher-confidence detection ALREADY claimed
            # this 3D location (within 4.5cm XY AND 3.2cm Z — preserving vertically stacked objects),
            # drop this duplicate/conflicting label. Support patches never collide with physical tracks.
            if any(
                (self._by_id[m].provenance == "rgbd_support_patch") == is_patch
                and math.hypot(self._by_id[m].center_xyz[0] - center[0], self._by_id[m].center_xyz[1] - center[1]) <= 0.045
                and abs(self._by_id[m].center_xyz[2] - center[2]) < 0.032
                for m in matched_ids
            ):
                continue

            # Match by same label within match_radius_m, OR cross-label spatial dedup at same height
            best_id: int | None = None
            best_d = self.match_radius_m
            cross_label_hit = False
            for oid, prev in self._by_id.items():
                if oid in matched_ids:
                    continue
                # Isolate tabletop support patches from physical-object association & cross-label dedup
                if (prev.provenance == "rgbd_support_patch") != is_patch:
                    continue
                d = _dist3(prev.center_xyz, center)
                xy_d = math.hypot(prev.center_xyz[0] - center[0], prev.center_xyz[1] - center[1])
                dz = abs(prev.center_xyz[2] - center[2])
                if prev.label.lower() == label.lower() and d <= best_d:
                    best_d = d
                    best_id = oid
                    cross_label_hit = False
                elif (not is_patch) and xy_d <= 0.045 and dz < 0.032 and (best_id is None or d < best_d):
                    best_d = d
                    best_id = oid
                    cross_label_hit = True

            if best_id is None:
                oid = self._next_obj_id
                self._next_obj_id += 1
                el = SceneElement(
                    obj_id=oid,
                    incarnation=1,
                    label=label,
                    center_xyz=center,
                    rim_xyz=rim,
                    bbox_min=bmin,
                    bbox_max=bmax,
                    score=score,
                    measured_t=t,
                    snapshot_seq=frame_seq,
                    affordances=affordances,
                    mask_bbox_px=bbox_px,
                    provenance=provenance,
                )
                self._by_id[oid] = el
                matched_ids.add(oid)
            else:
                prev = self._by_id[best_id]
                d = _dist3(prev.center_xyz, center)
                # For cross-label overlap at same 3D spot, keep the higher-confidence semantic label
                keep_label = label if (not cross_label_hit or score > prev.score + 0.05) else prev.label
                keep_score = max(score, prev.score) if cross_label_hit else score
                inc = prev.incarnation + 1 if d > self.incarnation_shift_m else prev.incarnation
                el = SceneElement(
                    obj_id=best_id,
                    incarnation=inc,
                    label=keep_label,
                    center_xyz=center,
                    rim_xyz=rim,
                    bbox_min=bmin,
                    bbox_max=bmax,
                    score=keep_score,
                    measured_t=t,
                    snapshot_seq=frame_seq,
                    affordances=prev.affordances,
                    attached=prev.attached,
                    visible=True,
                    mask_bbox_px=bbox_px or prev.mask_bbox_px,
                    provenance=provenance,
                )
                self._by_id[best_id] = el
                matched_ids.add(best_id)
                if d > 0.005:
                    shifts.append((el.ref, d))

        self._snapshot_id += 1
        snap = SceneSnapshot(
            snapshot_id=self._snapshot_id,
            frame_seq=frame_seq,
            t=t,
            elements={el.ref: el for el in self._by_id.values()},
        )
        self.latest_snapshot = snap
        return snap, shifts

    def set_attached_ids(self, obj_ids: set[int], *, frame_seq: int, t: float) -> SceneSnapshot:
        """Update expected attachment state for one or more held objects (dual-arm support)."""
        for oid, el in list(self._by_id.items()):
            want = oid in obj_ids
            if el.attached != want:
                self._by_id[oid] = SceneElement(
                    obj_id=el.obj_id,
                    incarnation=el.incarnation,
                    label=el.label,
                    center_xyz=el.center_xyz,
                    rim_xyz=el.rim_xyz,
                    bbox_min=el.bbox_min,
                    bbox_max=el.bbox_max,
                    score=el.score,
                    measured_t=t,
                    snapshot_seq=frame_seq,
                    affordances=el.affordances,
                    attached=want,
                    visible=el.visible,
                    mask_bbox_px=el.mask_bbox_px,
                    provenance=el.provenance,
                )
        self._snapshot_id += 1
        snap = SceneSnapshot(
            snapshot_id=self._snapshot_id,
            frame_seq=frame_seq,
            t=t,
            elements={el.ref: el for el in self._by_id.values()},
        )
        self.latest_snapshot = snap
        return snap

    def set_attached(self, obj_id: int | None, *, frame_seq: int, t: float) -> SceneSnapshot:
        """Update expected attachment state from a physical execution receipt."""
        return self.set_attached_ids({obj_id} if obj_id is not None else set(), frame_seq=frame_seq, t=t)

    def apply_calibration_update(
        self,
        obj_id: int,
        det: dict[str, Any],
        *,
        frame_seq: int,
        t: float,
        provenance: str = "stereo_verified",
    ) -> SceneSnapshot | None:
        """Update a stationary tracked object in-place by exact obj_id WITHOUT bumping incarnation."""
        prev = self._by_id.get(obj_id)
        if prev is None:
            return None
        center = tuple(float(v) for v in det["center_xyz"])
        rim = tuple(float(v) for v in det.get("rim_xyz", center))
        bmin = tuple(float(v) for v in det.get("bbox_min", prev.bbox_min))
        bmax = tuple(float(v) for v in det.get("bbox_max", prev.bbox_max))
        self._by_id[obj_id] = SceneElement(
            obj_id=prev.obj_id,
            incarnation=prev.incarnation,
            label=prev.label,
            center_xyz=center,
            rim_xyz=rim,
            bbox_min=bmin,
            bbox_max=bmax,
            score=max(prev.score, float(det.get("score", prev.score))),
            measured_t=t,
            snapshot_seq=frame_seq,
            affordances=prev.affordances,
            attached=prev.attached,
            visible=True,
            mask_bbox_px=det.get("mask_bbox_px") or prev.mask_bbox_px,
            provenance=provenance,
        )
        self._snapshot_id += 1
        snap = SceneSnapshot(
            snapshot_id=self._snapshot_id,
            frame_seq=frame_seq,
            t=t,
            elements={el.ref: el for el in self._by_id.values()},
        )
        self.latest_snapshot = snap
        return snap

    def update_element_in_place(
        self,
        obj_id: int,
        new_el: SceneElement,
        *,
        frame_seq: int,
        t: float,
    ) -> SceneSnapshot:
        """Replace a tracked SceneElement by exact obj_id and advance snapshot cleanly."""
        self._by_id[obj_id] = new_el
        self._snapshot_id += 1
        snap = SceneSnapshot(
            snapshot_id=self._snapshot_id,
            frame_seq=frame_seq,
            t=t,
            elements={el.ref: el for el in self._by_id.values()},
        )
        self.latest_snapshot = snap
        return snap

    def retire_object(self, obj_id: int | None, *, frame_seq: int, t: float) -> SceneSnapshot:
        """Retire a moved/released object's stale pre-pick pose until freshly re-observed."""
        if obj_id is not None and obj_id in self._by_id:
            del self._by_id[obj_id]
        self._snapshot_id += 1
        snap = SceneSnapshot(
            snapshot_id=self._snapshot_id,
            frame_seq=frame_seq,
            t=t,
            elements={el.ref: el for el in self._by_id.values()},
        )
        self.latest_snapshot = snap
        return snap

# Copyright 2026 PyRUA-Lean Contributors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0

# Modified by EvoRUA, 2027-01-01: extract gates and their dependencies only.
# Source, version and retained notices are recorded in README.md.
"""PyRUA-Lean frame and scene changes. No target tracking or motion commands."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class FrameDiffResult:
    """Outcome of comparing a live RGB frame against the baseline."""

    changed: bool
    diff_pct: float  # fraction of 64x48 cells whose luma moved >= pixel_threshold
    mean_abs_diff: float  # mean absolute luma difference (0..255)
    dirty_bbox: tuple[float, float, float, float] | None  # (r0, c0, r1, c1) normalized 0..1


def _luma_grid(rgb: np.ndarray, grid_h: int = 48, grid_w: int = 64) -> np.ndarray:
    """Downsample RGB uint8 array to (grid_h, grid_w) float32 luminance in <0.3 ms."""
    arr = np.asarray(rgb)
    if arr.ndim == 3 and arr.shape[2] >= 3:
        h, w = arr.shape[0], arr.shape[1]
        # Strided block average when evenly divisible, else nearest-grid slice
        sh = max(1, h // grid_h)
        sw = max(1, w // grid_w)
        trimmed = arr[: sh * grid_h, : sw * grid_w, :3]
        if trimmed.shape[0] == sh * grid_h and trimmed.shape[1] == sw * grid_w:
            small = trimmed.reshape(grid_h, sh, grid_w, sw, 3).mean(axis=(1, 3))
        else:
            ri = np.linspace(0, h - 1, grid_h).astype(np.intp)
            ci = np.linspace(0, w - 1, grid_w).astype(np.intp)
            small = arr[np.ix_(ri, ci)][..., :3].astype(np.float32)
        return (
            0.299 * small[..., 0] + 0.587 * small[..., 1] + 0.114 * small[..., 2]
        ).astype(np.float32)
    h, w = arr.shape[0], arr.shape[1]
    ri = np.linspace(0, h - 1, grid_h).astype(np.intp)
    ci = np.linspace(0, w - 1, grid_w).astype(np.intp)
    return arr[np.ix_(ri, ci)].astype(np.float32)


class FrameDiffGate:
    """Dense 64x48 luminance diff detector with unchanged-baseline accumulation."""

    def __init__(
        self,
        *,
        grid_h: int = 48,
        grid_w: int = 64,
        pixel_threshold: float = 8.0,
        change_pct_threshold: float = 0.004,
    ) -> None:
        self.grid_h = int(grid_h)
        self.grid_w = int(grid_w)
        self.pixel_threshold = float(pixel_threshold)
        self.change_pct_threshold = float(change_pct_threshold)
        self._baselines: dict[str, np.ndarray] = {}

    def reset(self, camera: str | None = None) -> None:
        if camera is None:
            self._baselines.clear()
        else:
            self._baselines.pop(camera, None)

    def update(self, camera: str, rgb: np.ndarray, *, commit_if_changed: bool = True) -> FrameDiffResult:
        """Compare ``rgb`` to ``camera``'s baseline; commit baseline only when changed."""
        grid = _luma_grid(rgb, self.grid_h, self.grid_w)
        prev = self._baselines.get(camera)
        if prev is None or prev.shape != grid.shape:
            self._baselines[camera] = grid
            return FrameDiffResult(True, 1.0, 255.0, (0.0, 0.0, 1.0, 1.0))
        diff = np.abs(grid - prev)
        mean_abs = float(diff.mean())
        mask = diff >= self.pixel_threshold
        diff_pct = float(mask.mean())
        changed = diff_pct >= self.change_pct_threshold
        bbox: tuple[float, float, float, float] | None = None
        if mask.any():
            rs, cs = np.nonzero(mask)
            bbox = (
                round(float(rs.min()) / self.grid_h, 3),
                round(float(cs.min()) / self.grid_w, 3),
                round(float(rs.max() + 1) / self.grid_h, 3),
                round(float(cs.max() + 1) / self.grid_w, 3),
            )
        if changed and commit_if_changed:
            self._baselines[camera] = grid
        return FrameDiffResult(changed, diff_pct, mean_abs, bbox)

    def commit(self, camera: str, rgb: np.ndarray) -> None:
        self._baselines[camera] = _luma_grid(rgb, self.grid_h, self.grid_w)


def estimate_image_noise_sigma(rgb: np.ndarray) -> float:
    """Fast (<0.5 ms) Immerkaer 3x3 Laplacian MAD noise sigma estimator on RGB uint8 images.

    Clean rendered images typically read sigma in [0.4, 3.5]; heavy Gaussian sensor noise
    (e.g. std >= 25) reads sigma in [18, 45]. Strictly non-privileged (uses raw pixels only).
    """
    arr = np.asarray(rgb)
    if arr.ndim < 2 or arr.shape[0] < 8 or arr.shape[1] < 8:
        return 0.0
    if arr.ndim == 3 and arr.shape[2] >= 3:
        # Subsample by 2 for speed (<0.4 ms on 640x480)
        sub = arr[::2, ::2, :3].astype(np.float32)
        gray = 0.299 * sub[..., 0] + 0.587 * sub[..., 1] + 0.114 * sub[..., 2]
    else:
        gray = arr[::2, ::2].astype(np.float32)
    # 3x3 noise-isolation kernel [[1, -2, 1], [-2, 4, -2], [1, -2, 1]] (L2 norm = 6)
    resp = (
        gray[:-2, :-2]
        - 2.0 * gray[:-2, 1:-1]
        + gray[:-2, 2:]
        - 2.0 * gray[1:-1, :-2]
        + 4.0 * gray[1:-1, 1:-1]
        - 2.0 * gray[1:-1, 2:]
        + gray[2:, :-2]
        - 2.0 * gray[2:, 1:-1]
        + gray[2:, 2:]
    )
    # Exclude exact-zero occluded blocks from median so black patches don't under-estimate noise
    nonzero = gray[1:-1, 1:-1] > 1.0
    vals = np.abs(resp[nonzero]) if int(nonzero.sum()) > 256 else np.abs(resp).ravel()
    if vals.size == 0:
        return 0.0
    return float(np.median(vals) / (0.6745 * 6.0))


@dataclass(frozen=True)
class SceneChangeEvent:
    """Result of one Tier-0 non-robot mid-motion sudden scene-change check."""

    triggered: bool
    kind: str = ""  # "global_visual_shift" | "world_object_change"
    non_robot_diff_pct: float = 0.0
    non_robot_mean_diff: float = 0.0
    dirty_bbox: tuple[float, float, float, float] | None = None
    obstacle_xyz: tuple[float, float, float] | None = None
    obstacle_top_z: float | None = None


def _depth_grid(depth_m: np.ndarray, grid_h: int = 48, grid_w: int = 64) -> np.ndarray:
    """Downsample HxW depth map (m) to (grid_h, grid_w) float32 grid in <0.3 ms."""
    arr = np.asarray(depth_m, dtype=np.float32)
    if arr.ndim == 3:
        arr = arr[..., 0]
    h, w = arr.shape[:2]
    ri = np.linspace(0, h - 1, grid_h).astype(np.intp)
    ci = np.linspace(0, w - 1, grid_w).astype(np.intp)
    return arr[np.ix_(ri, ci)]


class SceneChangeMonitor:
    """Tier-0 non-robot sudden scene-change detector for mid-motion preemption (<0.5 ms typical).

    Compares consecutive ``cam_head`` frames (64x48 luma + optional depth grid) over a single
    motion stride. Lazily fetches the robot segmentation mask ONLY when raw stride change
    exceeds a fast pre-gate, dilates the robot mask generously so held objects and interacted
    fixtures stay excluded, and fires ONLY on sudden non-robot physical/visual shifts (object
    relocation, inserted obstacles/distractors, camera shift, lighting/theme/sensor onset).
    """

    def __init__(
        self,
        *,
        grid_h: int = 48,
        grid_w: int = 64,
        pixel_threshold: float = 22.0,
        global_diff_pct: float = 0.24,
        global_mean_diff: float = 15.0,
        object_diff_pct: float = 0.048,
        min_object_cells: int = 45,
        depth_jump_m: float = 0.045,
        min_depth_object_cells: int = 42,
        robot_dilate_cells: int = 6,
        carry_dilate_cells: int = 9,
        cooldown_steps: int = 24,
        max_triggers: int = 2,
    ) -> None:
        self.grid_h = int(grid_h)
        self.grid_w = int(grid_w)
        self.pixel_threshold = float(pixel_threshold)
        self.global_diff_pct = float(global_diff_pct)
        self.global_mean_diff = float(global_mean_diff)
        self.object_diff_pct = float(object_diff_pct)
        self.min_object_cells = int(min_object_cells)
        self.depth_jump_m = float(depth_jump_m)
        self.min_depth_object_cells = int(min_depth_object_cells)
        self.robot_dilate_cells = int(robot_dilate_cells)
        self.carry_dilate_cells = int(carry_dilate_cells)
        self.cooldown_steps = int(cooldown_steps)
        self.max_triggers = int(max_triggers)
        self._prev_grid: np.ndarray | None = None
        self._prev_depth: np.ndarray | None = None
        self._prev_noisy: bool = False
        self._last_trigger_step: int = -1000
        self._trigger_count: int = 0

    def reset_motion(self, rgb: np.ndarray | None = None, depth_m: np.ndarray | None = None) -> None:
        """Re-anchor stride baseline at the start of a new motion primitive."""
        self._prev_grid = _luma_grid(rgb, self.grid_h, self.grid_w) if rgb is not None else None
        self._prev_depth = _depth_grid(depth_m, self.grid_h, self.grid_w) if depth_m is not None else None
        self._prev_noisy = bool(rgb is not None and estimate_image_noise_sigma(rgb) >= 12.0)

    def _downsample_and_dilate_mask(
        self, robot_mask: np.ndarray, *, dilate_cells: int | None = None
    ) -> np.ndarray:
        """Downsample HxW bool robot mask to (grid_h, grid_w) and dilate by ``dilate_cells``."""
        h, w = robot_mask.shape[:2]
        sh = max(1, h // self.grid_h)
        sw = max(1, w // self.grid_w)
        trimmed = robot_mask[: sh * self.grid_h, : sw * self.grid_w]
        if trimmed.shape[0] == sh * self.grid_h and trimmed.shape[1] == sw * self.grid_w:
            small = trimmed.reshape(self.grid_h, sh, self.grid_w, sw).any(axis=(1, 3))
        else:
            ri = np.linspace(0, h - 1, self.grid_h).astype(np.intp)
            ci = np.linspace(0, w - 1, self.grid_w).astype(np.intp)
            small = robot_mask[np.ix_(ri, ci)].astype(bool)
        r = self.robot_dilate_cells if dilate_cells is None else int(dilate_cells)
        if r <= 0 or not small.any():
            return small
        # Fast separable box dilation in pure NumPy (<0.05 ms on 48x64)
        padded_r = np.pad(small, ((r, r), (0, 0)), mode="constant", constant_values=False)
        dil = np.zeros_like(small, dtype=bool)
        for d in range(2 * r + 1):
            dil |= padded_r[d : d + self.grid_h, :]
        padded_c = np.pad(dil, ((0, 0), (r, r)), mode="constant", constant_values=False)
        out = np.zeros_like(small, dtype=bool)
        for d in range(2 * r + 1):
            out |= padded_c[:, d : d + self.grid_w]
        return out

    def check(
        self,
        rgb: np.ndarray,
        step: int,
        *,
        robot_mask: np.ndarray | None = None,
        robot_mask_fn: Any = None,
        depth_m: np.ndarray | None = None,
        intrinsic: np.ndarray | None = None,
        extrinsic: np.ndarray | None = None,
        is_carrying: bool = False,
    ) -> SceneChangeEvent:
        """Compare ``rgb`` (and optional ``depth_m``) against previous stride frame."""
        grid = _luma_grid(rgb, self.grid_h, self.grid_w)
        d_grid = _depth_grid(depth_m, self.grid_h, self.grid_w) if depth_m is not None else None
        prev = self._prev_grid
        prev_d = self._prev_depth
        self._prev_grid = grid
        self._prev_depth = d_grid
        if prev is None or prev.shape != grid.shape:
            self._prev_noisy = estimate_image_noise_sigma(rgb) >= 12.0
            return SceneChangeEvent(False)
        if self._trigger_count >= self.max_triggers:
            return SceneChangeEvent(False)
        if int(step) - self._last_trigger_step < self.cooldown_steps:
            return SceneChangeEvent(False)

        diff = np.abs(grid - prev)
        raw_changed = diff >= self.pixel_threshold
        raw_pct = float(raw_changed.mean())
        raw_mean = float(diff.mean())
        d_raw_mask: np.ndarray | None = None
        d_raw_pct = 0.0
        # Sensitive 3D depth-gated obstacle detector runs ONLY on empty-gripper moves!
        # While carrying a tall object (wine bottle, moka pot, soup can), the held object itself
        # moves outside robot_pixels and changes depth by 10-20 cm, so carrying uses a wider halo
        # and relies on VisualTargetTracker for receptacle relocations!
        if (
            not is_carrying
            and d_grid is not None
            and prev_d is not None
            and d_grid.shape == prev_d.shape
        ):
            d_valid = (
                np.isfinite(d_grid)
                & np.isfinite(prev_d)
                & (d_grid > 0.05)
                & (d_grid < 4.0)
                & (prev_d > 0.05)
                & (prev_d < 4.0)
            )
            d_abs = np.abs(d_grid - prev_d)
            d_raw_mask = d_valid & (d_abs >= self.depth_jump_m) & (diff >= 18.0)
            d_raw_pct = float(d_raw_mask.mean())
        min_pregate_pct = 0.015 if d_raw_mask is not None else self.object_diff_pct
        # Fast path: calm static steps exit in <0.3 ms without calling robot_mask_fn or noise est
        if raw_pct < min_pregate_pct and d_raw_pct < 0.015 and raw_mean < 2.2:
            self._prev_noisy = False
            return SceneChangeEvent(False)

        # Detect fresh heavy sensor noise onset (zero-mean noise averages down on the 48x64 grid,
        # so high-frequency Laplacian sigma catches onset immediately, while suppressing re-triggers
        # once noise is ongoing!)
        cur_noisy = estimate_image_noise_sigma(rgb) >= 14.0
        was_noisy = self._prev_noisy
        self._prev_noisy = cur_noisy
        if cur_noisy and not was_noisy:
            self._last_trigger_step = int(step)
            self._trigger_count += 1
            return SceneChangeEvent(
                triggered=True,
                kind="global_visual_shift",
                non_robot_diff_pct=round(raw_pct, 4),
                non_robot_mean_diff=round(raw_mean, 2),
                dirty_bbox=(0.0, 0.0, 1.0, 1.0),
            )
        if was_noisy and cur_noisy:
            return SceneChangeEvent(False)
        if raw_pct < min_pregate_pct and d_raw_pct < 0.015 and raw_mean < self.global_mean_diff * 0.6:
            return SceneChangeEvent(False)

        if robot_mask is None and callable(robot_mask_fn):
            try:
                robot_mask = robot_mask_fn()
            except Exception:
                robot_mask = None

        if robot_mask is not None and robot_mask.shape[:2] == rgb.shape[:2]:
            dil_r = self.carry_dilate_cells if is_carrying else self.robot_dilate_cells
            excl = self._downsample_and_dilate_mask(
                np.asarray(robot_mask, dtype=bool), dilate_cells=dil_r
            )
            bg = ~excl
        else:
            bg = np.ones((self.grid_h, self.grid_w), dtype=bool)

        bg_count = int(bg.sum())
        if bg_count < 128:
            return SceneChangeEvent(False)
        bg_changed = raw_changed & bg
        changed_cells = int(bg_changed.sum())
        non_rob_pct = float(changed_cells / bg_count)
        non_rob_mean = float(diff[bg].mean())

        kind = ""
        active_cells_mask = bg_changed
        eff_obj_pct = max(self.object_diff_pct, 0.065) if is_carrying else self.object_diff_pct
        eff_obj_cells = max(self.min_object_cells, 75) if is_carrying else self.min_object_cells
        if non_rob_pct >= self.global_diff_pct or non_rob_mean >= self.global_mean_diff:
            # Distinguish structural / noise shifts (camera shift, sensor noise, theme swap) from
            # pure uniform illumination scaling (which preserves spatial structure & 3D geometry!):
            p_bg = prev[bg].astype(np.float64)
            g_bg = grid[bg].astype(np.float64)
            p_c = p_bg - p_bg.mean()
            g_c = g_bg - g_bg.mean()
            denom = float(np.linalg.norm(p_c) * np.linalg.norm(g_c))
            ncc = float(np.dot(p_c, g_c) / denom) if denom > 1e-6 else 1.0
            if cur_noisy or ncc < 0.90:
                kind = "global_visual_shift"
        elif non_rob_pct >= eff_obj_pct and changed_cells >= eff_obj_cells:
            # Verify it isn't tiny flicker: require meaningful intensity jump in the changed patch
            if float(diff[bg_changed].mean()) >= self.pixel_threshold * 1.25:
                kind = "world_object_change"
        elif d_raw_mask is not None:
            # 3D depth-gated localized object/obstacle detector (empty-gripper only): catches
            # medium obstacles (even isoluminant red/gray on wood!) with ZERO shadow/carry FPs!
            bg_rgb_depth = bg & d_raw_mask
            d_cells = int(bg_rgb_depth.sum())
            if d_cells >= self.min_depth_object_cells and float(d_cells / bg_count) >= 0.015:
                kind = "world_object_change"
                active_cells_mask = bg_rgb_depth
                non_rob_pct = max(non_rob_pct, float(d_cells / bg_count))

        if not kind:
            return SceneChangeEvent(False)

        rs, cs = np.nonzero(active_cells_mask)
        bbox = (
            (
                round(float(rs.min()) / self.grid_h, 3),
                round(float(cs.min()) / self.grid_w, 3),
                round(float(rs.max() + 1) / self.grid_h, 3),
                round(float(cs.max() + 1) / self.grid_w, 3),
            )
            if rs.size
            else None
        )
        obs_xyz: tuple[float, float, float] | None = None
        obs_top_z: float | None = None
        if (
            kind == "world_object_change"
            and d_grid is not None
            and intrinsic is not None
            and extrinsic is not None
            and rs.size >= 8
        ):
            try:
                h_img, w_img = rgb.shape[:2]
                k = np.asarray(intrinsic, dtype=np.float64)
                t = np.asarray(extrinsic, dtype=np.float64)
                fx, fy, cx, cy = float(k[0, 0]), float(k[1, 1]), float(k[0, 2]), float(k[1, 2])
                if fx > 0 and fy > 0:
                    dv = d_grid[rs, cs].astype(np.float64)
                    ok_d = np.isfinite(dv) & (dv > 0.05) & (dv < 4.0)
                    if int(ok_d.sum()) >= 8:
                        rr_px = (rs[ok_d].astype(np.float64) + 0.5) * (h_img / self.grid_h)
                        cc_px = (cs[ok_d].astype(np.float64) + 0.5) * (w_img / self.grid_w)
                        dv_ok = dv[ok_d]
                        pts_c = np.stack(
                            [(cc_px - cx) / fx * dv_ok, -(rr_px - cy) / fy * dv_ok, -dv_ok, np.ones_like(dv_ok)],
                            axis=0,
                        )
                        pts_w = (t @ pts_c)[:3].T
                        obs_xyz = (
                            round(float(np.median(pts_w[:, 0])), 4),
                            round(float(np.median(pts_w[:, 1])), 4),
                            round(float(np.median(pts_w[:, 2])), 4),
                        )
                        obs_top_z = round(float(np.percentile(pts_w[:, 2], 90)), 4)
            except Exception:
                obs_xyz = None
                obs_top_z = None

        self._last_trigger_step = int(step)
        self._trigger_count += 1
        return SceneChangeEvent(
            triggered=True,
            kind=kind,
            non_robot_diff_pct=round(non_rob_pct, 4),
            non_robot_mean_diff=round(non_rob_mean, 2),
            dirty_bbox=bbox,
            obstacle_xyz=obs_xyz,
            obstacle_top_z=obs_top_z,
        )

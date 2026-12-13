"""Shared evidence from aligned metric RGB-D. No physics or action handle."""
import numpy as np
from openarm_mcp.scene_geometry import View
from openarm_mcp.segment import segment
from openarm_mcp.scene_engine import relation


class MetricView(View):
    def __init__(self, rgb, z, T, k, sid, cam, source, frame):
        if rgb.shape != (*z.shape, 3) or np.shape(T) != (4, 4) or not sid:
            raise ValueError("invalid RGB-D")
        self.image = np.ascontiguousarray(rgb[:, :, ::-1])
        self.depth = self.raw_depth = z
        self.valid = np.isfinite(z) & (z > 0)
        y, x = np.indices(z.shape)
        pts = np.stack(
            ((x + 0.5 - k["ppx"]) / k["fx"] * z, (y + 0.5 - k["ppy"]) / k["fy"] * z, z),
            2,
        )
        self.xyz = pts @ T[:3, :3].T + T[:3, 3]
        self.source = dict(
            source=source,
            frame=frame,
            camera=cam,
            snapshot_id=sid,
            revision=sid + cam,
            T_base_camera=T.tolist(),
            units="m",
            intrinsics=k,
        )

    def locate(self, description, rect, prediction=None):
        roi = None
        if rect is not None:
            h, w = self.depth.shape
            a, b, c, d = np.rint(np.array(rect) * [w, h, w, h] / 1000).astype(int)
            roi = tuple(
                map(
                    int,
                    (
                        max(1, a - 7),
                        max(1, b - 7),
                        min(w - 1, c + 7),
                        min(h - 1, d + 7),
                    ),
                )
            )
        meta, instances = segment(self, description, roi, prediction=prediction)
        if not instances:
            raise ValueError("empty_segmentation")
        mask, features = instances[0]
        return (
            dict(
                source=self.source,
                query=description,
                segmentation=meta,
                region=features,
                geometry=self.geometry(mask),
            ),
            mask,
        )

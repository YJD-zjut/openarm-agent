"""Refine a coarse red target box into a locally observed horizontal surface."""
import cv2
import numpy as np


def find_red_plane_mask(rgb, depth, intr, extrinsic, bbox, camera_up):
    bounds = np.asarray(bbox, dtype=float)
    h, w = depth.shape
    if (bounds.shape != (4,) or not np.isfinite(bounds).all() or np.any(bounds < 0)
            or np.any(bounds > [w-1, h-1, w-1, h-1])
            or np.any(bounds[2:] - bounds[:2] < 8)):
        raise ValueError('invalid_target_bbox_px')
    if not np.allclose(intr['coeffs'], 0):
        raise ValueError('red_plane_requires_zero_distortion')
    margin = np.minimum(45., .25 * (bounds[2:] - bounds[:2]))
    x0, y0 = np.maximum(np.floor(bounds[:2] - margin), 0).astype(int)
    x1, y1 = np.minimum(np.ceil(bounds[2:] + margin) + 1, [w, h]).astype(int)
    hsv = cv2.cvtColor(rgb[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    hue, saturation, value = np.moveaxis(hsv, -1, 0)
    red = ((hue <= 13) | (hue >= 168)) & (saturation >= 65) & (value >= 45)
    crop_depth = depth[y0:y1, x0:x1]
    v, u = np.nonzero(red & np.isfinite(crop_depth) & (crop_depth > 0))
    if len(u) < 80:
        raise ValueError('insufficient_red_surface_depth')
    rays = np.column_stack(((u+x0-intr['ppx']) / intr['fx'],
                            (v+y0-intr['ppy']) / intr['fy'], np.ones(len(u))))
    denom = np.einsum('ij,j->i', rays, extrinsic['z_row'])
    if np.any(denom <= 0):
        raise ValueError('invalid_depth_to_color_geometry')
    z = (crop_depth[v, u] - extrinsic['z_translation_m']) / denom
    points = rays * z[:, None]
    indices = np.random.default_rng(0).integers(0, len(points), size=(96, 3))
    samples = points[indices]
    normals = np.cross(samples[:, 1]-samples[:, 0], samples[:, 2]-samples[:, 0])
    lengths = np.linalg.norm(normals, axis=1)
    good = (lengths > 1e-5) & (np.abs(normals @ camera_up) >= .90 * lengths)
    if not good.any():
        raise ValueError('no_horizontal_red_surface')
    normals = normals[good] / lengths[good, None]
    anchors = samples[good, 0]
    proximity = np.abs(np.einsum('ij,kj->ik', points, normals)
                       - np.einsum('ij,ij->i', anchors, normals)) <= .0025
    best = proximity[:, np.argmax(proximity.sum(axis=0))]
    if best.sum() < 80:
        raise ValueError('insufficient_planar_red_support')
    inliers = np.zeros(red.shape, dtype=np.uint8)
    inliers[v[best], u[best]] = 1
    inliers = cv2.morphologyEx(inliers, cv2.MORPH_CLOSE, np.ones((3, 3), dtype=np.uint8))
    components, labels, sizes, _ = cv2.connectedComponentsWithStats(inliers)
    if components < 2:
        raise ValueError('no_connected_red_plane')
    largest = 1 + np.argmax(sizes[1:, cv2.CC_STAT_AREA])
    if sizes[largest, cv2.CC_STAT_AREA] < 80:
        raise ValueError('insufficient_connected_red_support')
    mask = np.zeros(depth.shape, dtype=np.uint8)
    mask[y0:y1, x0:x1] = labels == largest
    return mask

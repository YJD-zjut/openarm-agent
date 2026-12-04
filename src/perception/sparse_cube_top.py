"""Recover the top of a 50 mm red cube inside a VLM-selected object ROI."""
import cv2
import numpy as np

from perception.wrist_top_face import detect_red_top_face_candidate


def recover_top(image, depth, rgbd, bbox, base_camera):
    h, w = depth.shape
    box = np.asarray(bbox, dtype=float)
    if (box.shape != (4,) or not np.isfinite(box).all() or
            np.any(box < 0) or np.any(box > 1000) or np.any(box[:2] >= box[2:])):
        raise ValueError('invalid_target_bbox')
    limits = np.array([w, h])
    lo = np.maximum(0, np.floor(box[:2]*limits/1000).astype(int)-24)
    hi = np.minimum(limits, np.ceil(box[2:]*limits/1000).astype(int)+24)
    region = image[lo[1]:hi[1], lo[0]:hi[0]]
    hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
    red = ((hsv[:,:,0] <= 12) | (hsv[:,:,0] >= 170)) & (hsv[:,:,1] >= 90)
    if not np.any(red):
        raise ValueError('red_target_not_found_in_bbox')
    intr = rgbd['intrinsics']
    if np.any(intr['coeffs']):
        raise ValueError('unsupported_color_intrinsics')
    g = rgbd['depth_from_color']
    def rays(points):
        return np.column_stack(((points[:,0]-intr['ppx'])/intr['fx'],
                                (points[:,1]-intr['ppy'])/intr['fy'], np.ones(len(points))))
    rng = np.random.default_rng(0)
    accepted = []
    for percentile in (40, 45, 48, 50, 52, 55):
        threshold = int(np.percentile(hsv[:,:,2][red], percentile))
        try:
            face = detect_red_top_face_candidate(region, min_value=threshold, close_kernel_px=3)
        except ValueError:
            continue
        polygon = face.polygon_px + lo
        if np.any(polygon < 0) or np.any(polygon >= limits):
            continue
        mask = cv2.fillConvexPoly(np.zeros((h,w), np.uint8), polygon.astype(np.int32), 1)
        inner = cv2.erode(mask, np.ones((11,11), np.uint8)).astype(bool)
        y,x = np.nonzero(inner & np.isfinite(depth) & (depth > 0))
        if len(x) < 120:
            continue
        pixels = np.column_stack((x,y))
        ray = rays(pixels)
        scale = ray @ g['z_row']
        if np.any(scale <= .01):
            continue
        cloud = ray * ((depth[y,x]-g['z_translation_m'])/scale)[:,None]
        samples = cloud[np.argsort(rng.random((96,len(cloud))), axis=1)[:,:3]]
        normals = np.cross(samples[:,1]-samples[:,0], samples[:,2]-samples[:,0])
        norms = np.linalg.norm(normals,axis=1)
        normals = normals[norms>1e-9]/norms[norms>1e-9,None]
        if not len(normals):
            continue
        anchors = samples[norms>1e-9,0]
        horizontal = np.abs(normals @ base_camera[2,:3]) >= np.cos(np.deg2rad(20))
        if not horizontal.any():
            continue
        normals, anchors = normals[horizontal], anchors[horizontal]
        votes = np.abs(cloud @ normals.T - np.sum(anchors*normals,axis=1)) < .002
        inliers = votes[:,votes.sum(axis=0).argmax()]
        if inliers.sum() < 100 or inliers.mean() < .45:
            continue
        support = pixels[inliers].astype(np.float32)
        hull = cv2.convexHull(support)
        area = cv2.contourArea(polygon.astype(np.float32))
        spread = cv2.contourArea(hull)/area
        center = face.center_px+lo
        if spread < .25 or cv2.pointPolygonTest(hull, tuple(map(float,center)), False) < 0:
            continue
        q = cloud[inliers]
        middle = q.mean(axis=0)
        normal = np.linalg.svd(q-middle,full_matrices=False)[2][-1]
        if abs(normal @ base_camera[2,:3]) < np.cos(np.deg2rad(20)):
            continue
        offset = middle @ normal
        directions = rays(polygon)
        denom = directions @ normal
        if np.any(np.abs(denom)<.05):
            continue
        corners = directions * (offset/denom)[:,None]
        edges = np.linalg.norm(np.roll(corners,-1,axis=0)-corners,axis=1)
        diagonals = np.linalg.norm(corners[:2]-corners[2:],axis=1)
        error = np.max(np.abs(np.r_[edges,diagonals/np.sqrt(2)]-.05))
        if np.any(corners[:,2]<=0):
            continue
        accepted.append((error, dict(polygon_px=polygon.tolist(), center_px=center.tolist(),
            corners_camera_m=corners.tolist(), center_camera_m=corners.mean(axis=0).tolist(),
            normal_camera=normal.tolist(), offset_m=float(offset), edge_lengths_mm=(edges*1000).tolist(),
            inliers=int(inliers.sum()), inlier_fraction=float(inliers.mean()), support_area_fraction=spread,
            valid_depth_fraction=float(len(x)/inner.sum()),
            max_size_error_mm=float(error*1000), size_consistent=bool(error <= .013),
            rms_mm=float(np.std((q-middle)@normal)*1000)), q))
    if not accepted:
        raise ValueError('top_face_insufficient_square_plane_evidence')
    accepted.sort(key=lambda item: (not item[1]['size_consistent'], -cv2.contourArea(
        np.asarray(item[1]['polygon_px'], dtype=np.float32))))
    best_error, best, support = accepted[0]
    for error, alternate, _ in accepted[1:]:
        if (best['size_consistent'] and alternate['size_consistent'] and abs(error-best_error) < .003 and
                np.linalg.norm(np.subtract(best['center_camera_m'],alternate['center_camera_m'])) > .008):
            raise ValueError('ambiguous_top_face_geometry')
    return best, support


def refine_projected_top_edges(image, prior):
    """Find four local image edges around an independently projected top face."""
    prior = np.asarray(prior, dtype=float)
    if prior.shape != (4, 2) or not np.isfinite(prior).all():
        raise ValueError('invalid_projected_top_corners')
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    contours = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 15, 45)
    detected = cv2.HoughLinesP(contours, 1, np.pi / 180, 22,
                              minLineLength=34, maxLineGap=10)
    if detected is None:
        raise ValueError('no_top_boundary_lines')
    segments = detected.reshape(-1, 2, 2).astype(float)
    lines = []
    for start, end in zip(prior, np.roll(prior, -1, axis=0)):
        vec = end - start
        size = np.linalg.norm(vec)
        if size < 20:
            raise ValueError('projected_top_edge_too_short')
        direction = vec / size
        perpendicular = np.array([-direction[1], direction[0]])
        best = None
        for segment in segments:
            diff = segment - start
            along = np.sort(diff @ direction)
            overlap = min(along[1], size) - max(along[0], 0)
            dist = np.max(np.abs(diff @ perpendicular))
            tangent = segment[1] - segment[0]
            angle = np.degrees(np.arccos(np.clip(
                abs(tangent @ direction) / np.linalg.norm(tangent), 0, 1)))
            if overlap < .30 * size or dist > 38 or angle > 20:
                continue
            score = overlap - .6 * dist - 1.5 * angle
            if best is None or score > best[0]:
                best = score, segment
        if best is None:
            raise ValueError('projected_top_edge_unsupported')
        lines.append(np.cross(*np.c_[best[1], np.ones(2)]))
    corners = np.cross(np.roll(lines, 1, axis=0), lines)
    if np.any(np.abs(corners[:, 2]) < 1e-8):
        raise ValueError('top_boundary_lines_parallel')
    polygon = corners[:, :2] / corners[:, 2:]
    h, w = gray.shape
    if (np.any(polygon < 0) or np.any(polygon >= [w, h])
            or np.linalg.norm(polygon - prior, axis=1).max() > 45
            or not cv2.isContourConvex(polygon.astype(np.float32))):
        raise ValueError('refined_top_boundary_inconsistent')
    return polygon

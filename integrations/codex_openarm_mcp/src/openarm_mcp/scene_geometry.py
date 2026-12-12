"""RGB-D geometry in metres. Never creates a planning scene or control request."""

import hashlib
import cv2
import numpy as np
from planning.object_grasp import validate_rgbd, transform


class View:
    def __init__(self, sid, frame, calibration):
        parts = frame['components']
        name = frame['camera_name']
        meta = parts['rgbd_metadata']
        k = meta['intrinsics']
        image = cv2.imdecode(np.frombuffer(frame['image_bytes'], np.uint8), cv2.IMREAD_COLOR)
        depth = np.frombuffer(frame['depth_bytes'], '<f4').reshape(k['height'], k['width'])
        if image is None or not frame['revision'] or name not in ('d415','d435'):
            raise ValueError('invalid_rgbd_identity')
        validate_rgbd(image, depth, meta)
        self.image = image
        reference, error = calibration.working_calibration(frame)
        joints = parts.get('joint_state', {})
        tcp = None
        if (frame.get('pairing') == 'legacy_rgbd_joint_timestamp_checked'
                and joints.get('name') == list(calibration.model.joint_names)):
            tcp = transform(calibration.model.forward(joints['position']))
        base = None
        if reference:
            if name == 'd415':
                base = transform(calibration.base_camera)
            elif tcp is not None:
                base = transform(tcp @ calibration.hand)
            else:
                error = 'wrist_requires_paired_joints'
        self.source = dict(snapshot_id=sid, revision=frame['revision'], camera=name,
            rgb_sha256=hashlib.sha256(frame['image_bytes']).hexdigest(),
            depth_sha256=hashlib.sha256(frame['depth_bytes']).hexdigest(),
            source=frame['source'], units='m', camera_serial=parts['image'].get('camera_serial'),
            rgbd=meta, joint_rgb_skew_ms=frame.get('joint_rgb_skew_ms'),
            joints=joints or None, T_base_tcp=tcp.tolist() if tcp is not None else None,
            T_base_camera=base.tolist() if base is not None else None,
            frame='openarm_body_link0' if base is not None else name+'_optical',
            calibration=reference['working_configuration']['version'] if reference else None,
            extrinsics_verified=False, transform_error=error)
        y,x = np.indices(depth.shape)
        rays = np.stack(((x-k['ppx'])/k['fx'], (y-k['ppy'])/k['fy'], np.ones_like(x)), -1)
        # Aligned Z16 is measured along the depth imager's optical axis.
        g = meta['depth_from_color']
        scale = rays @ np.asarray(g['z_row'])
        if not np.isfinite(scale).all() or scale.min() <= 0:
            raise ValueError('invalid_depth_transform')
        z = (depth-g['z_translation_m'])/scale
        self.valid = np.isfinite(z) & (z>0) & (depth>0)
        points = rays * np.where(self.valid,z,np.nan)[...,None]
        self.xyz = points if base is None else points @ base[:3,:3].T + base[:3,3]
        self.raw_depth = depth
        self.depth = z

    def pixel(self, uv):
        u,v = uv
        h,w = self.valid.shape
        if not (0<=u<w and 0<=v<h and self.valid[v,u]):
            raise ValueError('invalid_pixel_or_missing_depth')
        return self.xyz[v,u].tolist()

    def inliers(self, mask):
        if mask.shape != self.valid.shape or mask.dtype != bool or not mask.any():
            raise ValueError('invalid_mask')
        valid = mask & self.valid
        z = self.depth[valid]
        if len(z)<20:
            raise ValueError('insufficient_depth')
        median = np.median(z)
        mad = np.median(abs(z-median))
        kept = valid & (abs(self.depth-median)<=max(.01, 5*mad))
        points = self.xyz[kept]
        if len(points)<20:
            raise ValueError('insufficient_inliers')
        return kept, mad

    def geometry(self, mask):
        kept, mad = self.inliers(mask)
        points = self.xyz[kept]
        valid = mask & self.valid
        center = points.mean(0)
        values, axes = np.linalg.eigh(np.cov(points.T))
        axes = axes[:,::-1].copy()
        axes[:,2] = np.cross(axes[:,0],axes[:,1])
        local = (points-center) @ axes
        lo,hi = local.min(0),local.max(0)
        return dict(valid_fraction=float(valid.sum()/mask.sum()), points=len(points),
            rejected_depth_samples=int(valid.sum())-len(points), depth_mad_m=float(mad),
            visible_centroid_m=center.tolist(), aabb_m=[points.min(0).tolist(), points.max(0).tolist()],
            obb=dict(center_m=(center+axes@((hi+lo)/2)).tolist(), dimensions_m=(hi-lo).tolist(),
                     axes_columns=axes.tolist()), pca_variance_m2=values[::-1].tolist(),
            dominant_normal_unsigned=axes[:,2].tolist() if values[0]*5<values[1] else None,
            complete_dimensions=None, object_pose=None,
            uncertainty='Visible samples only. PCA axes may flip or rotate. Mask leakage and occlusion bias bounds.')

    def support(self, cell=.02, footprint=.06, exclude=None):
        """Dominant observed support hypothesis. Unseen/occluded cells never count as clear."""
        points = self.xyz[self.valid if exclude is None else self.valid & ~exclude]
        if len(points)<300:
            raise ValueError('insufficient_plane_data')
        rng = np.random.default_rng(17)
        sample = points[rng.choice(len(points),min(5000,len(points)),replace=False)]
        best = np.zeros(len(sample),bool)
        for _ in range(96):
            a,b,c = sample[rng.choice(len(sample),3,replace=False)]
            normal = np.cross(b-a,c-a)
            norm = np.linalg.norm(normal)
            if norm<1e-6:
                continue
            normal /= norm
            if self.source['T_base_camera'] and abs(normal[2])<.9:
                continue
            inside = abs((sample-a) @ normal)<.006
            if inside.sum()>best.sum():
                best = inside
        if best.mean()<.2:
            raise ValueError('no_dominant_support')
        origin = sample[best].mean(0)
        normal = np.linalg.eigh(np.cov(sample[best].T))[1][:,0]
        if normal[2]*(1 if self.source['T_base_camera'] else -1)<0:
            normal *= -1
        x = np.cross([0,1,0],normal)
        if np.linalg.norm(x)<1e-5:
            raise ValueError('ill_conditioned_plane')
        x /= np.linalg.norm(x)
        axes = np.column_stack([x,np.cross(normal,x),normal])
        local = (points-origin)@axes
        cells = np.floor(local[:,:2]/cell).astype(int)+50
        ok = ((cells>=0)&(cells<100)).all(1)
        u,v = cells[ok].T
        height = np.full((100,100),-np.inf)
        count = np.zeros_like(height)
        np.maximum.at(height,(v,u),local[ok,2])
        np.add.at(count,(v,u),abs(local[ok,2])<.006)
        clear = ((count>=5)&(height<.008)).astype(np.uint8)
        radius = int(np.ceil(footprint/(2*cell)))
        candidates = cv2.erode(clear,np.ones((2*radius+1,)*2,np.uint8),borderValue=0)
        rows,cols = np.nonzero(candidates)
        centers = (np.column_stack([cols,rows]) - 49.5)*cell
        positions = centers @ axes[:,:2].T+origin
        return dict(origin_m=origin.tolist(), normal=normal.tolist(), axes_columns=axes.tolist(),
                    sample_inlier_ratio=float(best.mean()), grid_cell_m=cell, footprint_m=footprint,
                    candidate_count=len(positions), candidate_centers_m=positions[::max(1,len(positions)//12)][:12].tolist(),
                    clearance_verified=False, interpretation='Observed plane patches only. Verify support, occlusion and reach.'), height

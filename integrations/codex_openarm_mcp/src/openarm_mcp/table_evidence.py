"""Nominal finger distances to the configured infinite tabletop plane. No motion."""
import numpy as np
from scipy.spatial.transform import Rotation
from .decision_evidence import DecisionEvidence, ROOT, origin_transform, read_json


def pose(p):
    t = np.eye(4)
    t[:3, 3] = [p['position'][k] for k in 'xyz']
    t[:3, :3] = Rotation.from_quat([p['orientation'][k] for k in 'xyzw']).as_matrix()
    return t


class TableEvidence:
    def __init__(self, geometry, slide):
        model = geometry.model
        joint = next(j for j in model.robot.joints if j.child == 'openarm_body_link0')
        table = read_json(ROOT/'config/scene/measured_20261130.json')['protected']['front_table']['value']
        if (joint.parent != 'world' or joint.joint_type != 'fixed'
                or table['header']['frame_id'] != 'world'
                or len(table['primitives']) != 1 or table['primitives'][0]['type'] != 1):
            raise ValueError('unsupported_table_frame_or_shape')
        t = np.linalg.inv(origin_transform(joint.origin)) @ pose(table['pose']) @ pose(table['primitive_poses'][0])
        self.normal = t[:3, 2]
        self.offset = self.normal @ t[:3, 3] + table['primitives'][0]['dimensions'][2]/2
        mesh = DecisionEvidence(geometry)
        self.vertices = dict(mesh.finger_vertices(np.eye(4), slide))
        self.info = dict(slide_m=slide, mesh_sha256=mesh.mesh_hash, execution_authorized=False,
                         source='measured_20261130/front_table + nominal URDF collision mesh',
                         scope='Signed mm above infinite tabletop plane. Fingers only, sampled nominal poses. '
                               'Excludes tracking error, other obstacles and continuous clearance.')

    def minimum(self, poses):
        poses = np.asarray(poses, float)
        if poses.ndim != 3 or poses.shape[1:] != (4, 4) or not len(poses) or not np.isfinite(poses).all():
            raise ValueError('invalid_samples')
        n = self.normal @ poses[:, :3, :3]
        d = poses[:, :3, 3] @ self.normal - self.offset
        return {side: float(((n @ vertices.T).min(axis=1) + d).min()*1000)
                for side, vertices in self.vertices.items()}

    def paths(self, model, plan, reference):
        if list(plan['joint_names']) != list(model.joint_names):
            raise ValueError('joint_order_mismatch')
        result = dict(self.info)
        for name, points in [('moveit_waypoints', [p['positions'] for p in plan['points']]),
                             ('final_approach_reference', reference[:, 1:])]:
            unique = np.unique(np.asarray(points), axis=0)
            result[name] = dict(sample_count=len(points), minimum_mm=self.minimum(
                [model.forward(q) for q in unique]))
        return result


def preview_gaps(geometry, candidates):
    try:
        table = TableEvidence(geometry, .044)
        values = [table.minimum([c['key_tcp_poses']['grasp']]) for c in candidates]
        return dict(table.info, endpoint_only=True), values
    except (OSError, ValueError, KeyError, TypeError, AttributeError, StopIteration, IndexError):
        return dict(available=False, execution_authorized=False), []

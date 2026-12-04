"""Local image response in px/mm of *measured base-XY* displacement."""
from dataclasses import dataclass, asdict
from datetime import datetime
import numpy as np


@dataclass(frozen=True)
class LocalGeometry:
    matrix: tuple
    joints_rad: tuple
    expires_at: datetime
    camera_serial: str
    reference_px: tuple
    verified: bool
    synthetic: bool
    residual_px: float
    frame_id: str = 'openarm_body_link0'

    def metadata(self):
        return {**asdict(self), 'expires_at': self.expires_at.isoformat()}

    def delta(self, pixel, snapshot, now, limit_mm=2.0, *, simulation=False):
        if (not self.verified or self.synthetic != simulation or now >= self.expires_at
                or snapshot.camera_id != 'd435' or not snapshot.tcp_fk
                or snapshot.tcp_fk.get('frame_id') != self.frame_id):
            raise ValueError('geometry_not_admitted')
        camera = snapshot.robot_state['camera']['d435']
        if str(camera.get('camera_serial')) != self.camera_serial:
            raise ValueError('camera_mount_not_matched')
        actual = np.array(snapshot.robot_state['joint_state']['position'])
        if actual.shape != (7,) or not np.isfinite(actual).all() or np.max(abs(actual-self.joints_rad)) > .025:
            raise ValueError('outside_calibration_pose')
        point = np.asarray(pixel, dtype=float)
        if point.shape != (2,) or not np.isfinite(point).all() or np.any(point < 0) or np.any(point > [639, 479]):
            raise ValueError('invalid_pixel')
        if not np.isfinite(limit_mm) or not 0 < limit_mm <= 2:
            raise ValueError('invalid_step_limit')
        reference = np.asarray(self.reference_px, dtype=float)
        if (reference.shape != (2,) or not np.isfinite(reference).all()
                or np.any(reference < 0) or np.any(reference > [639, 479])
                or not np.isfinite(self.residual_px) or not 0 <= self.residual_px <= 2):
            raise ValueError('invalid_calibration_evidence')
        matrix = check_matrix(self.matrix)
        xy = np.linalg.solve(matrix, reference-point)
        length = np.linalg.norm(xy)
        if length < 1e-9:
            raise ValueError('no_alignment_delta')
        return [*map(float, xy * min(1, limit_mm / length) / 1000), 0.0]


def check_matrix(matrix):
    matrix = np.asarray(matrix, dtype=float)
    if matrix.shape != (2, 2) or not np.isfinite(matrix).all():
        raise ValueError('invalid_jacobian')
    singular = np.linalg.svd(matrix, compute_uv=False)
    if singular[-1] < .1 or singular[0] / singular[-1] > 20:
        raise ValueError('degenerate_jacobian')
    return matrix


def fit_jacobian(actual_xy_mm, image_uv_px, *, heldout=None):
    xy, uv = map(lambda a: np.asarray(a, dtype=float), (actual_xy_mm, image_uv_px))
    if (xy.ndim != 2 or xy.shape[1] != 2 or uv.shape != xy.shape
            or not np.isfinite(xy).all() or not np.isfinite(uv).all()
            or np.linalg.matrix_rank(xy) != 2 or np.linalg.cond(xy) > 20):
        raise ValueError('degenerate_calibration')
    matrix = check_matrix(np.linalg.lstsq(xy, uv, rcond=None)[0].T)
    prediction = xy @ matrix.T
    residual = float(np.max(np.linalg.norm(prediction-uv, axis=1)))
    if heldout is not None:
        actual, measured = map(lambda a: np.asarray(a, dtype=float), heldout)
        if (actual.shape != (2,) or measured.shape != (2,) or not np.isfinite(actual).all()
                or not np.isfinite(measured).all() or np.linalg.norm(measured) < 1):
            raise ValueError('invalid_heldout_sample')
        expected = matrix @ actual
        residual = max(residual, float(np.linalg.norm(expected-measured)))
        if expected @ measured <= 0 or residual > 2:
            raise ValueError('heldout_direction_or_residual_failed')
    return matrix, residual


def grasp_state(*, contact, lifted, visual_object_lifted):
    if visual_object_lifted is False:
        return 'grasp_failed'
    if lifted and visual_object_lifted is True:
        return 'grasp_confirmed'
    return 'grasp_candidate' if contact else 'uncertain'


def assess_grasp_evidence(*, contact_candidate, robot_lift_mm,
                          visible_surface_rise_mm=None, rise_uncertainty_mm=None,
                          depth_valid=False, visual_lift=None,
                          full_object_clearance=None, sustained_hold=None):
    """Fuse explicit observations without equating top-surface rise to full lift.

    All heights must use a fixed reference frame. Wrist-camera raw depth changes
    are invalid inputs unless camera motion was compensated. Missing uncertainty
    or unknown bottom clearance must remain unknown, not be invented.
    """
    from math import isfinite
    numeric = (visible_surface_rise_mm, rise_uncertainty_mm)
    depth_supported = (depth_valid is True and all(type(v) in (int, float)
                       and isfinite(v) for v in numeric)
                       and rise_uncertainty_mm >= 0
                       and visible_surface_rise_mm > rise_uncertainty_mm)
    robot_moved = (type(robot_lift_mm) in (int, float)
                   and isfinite(robot_lift_mm) and robot_lift_mm > 0)
    if (contact_candidate is True and robot_moved
            and full_object_clearance is True and sustained_hold is True
            and (depth_supported or visual_lift is True)):
        state, reason = 'grasp_confirmed', 'clearance_and_sustained_object_lift_supported'
    elif contact_candidate is True and robot_moved and depth_supported:
        state, reason = 'lift_candidate', 'visible_surface_rose_but_full_clearance_or_hold_unconfirmed'
    elif visual_lift is False and not depth_supported:
        state, reason = 'uncertain', 'no_sufficient_object_lift_evidence'
    else:
        state, reason = ('grasp_candidate' if contact_candidate is True else 'uncertain'), 'insufficient_combined_evidence'
    return {'state': state, 'reason': reason, 'depth_supports_visible_surface_rise': depth_supported,
            'full_object_clearance': full_object_clearance,
            'sustained_hold': sustained_hold,
            'conflicting_visual_depth': visual_lift is False and depth_supported,
            'automatic_retry_authorized': False}

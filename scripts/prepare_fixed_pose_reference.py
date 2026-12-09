"""Generate an offline joint CSV for one fixed-orientation Cartesian out/back."""
import argparse
import json
import logging
import time
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from local_x5_reference import ROOT, SerialChainKinematics


def plan(model, start, displacement, anchor=None, motion_seconds=4, goal_rotation=None,
         *, outbound_only=False, start_hold=2., end_hold=6., diagnostics=None, outbound_seed=None):
    began=time.perf_counter();iterations=0
    target = model.forward(start)
    if goal_rotation is not None:
        rotation_delta = Rotation.from_matrix(goal_rotation @ target[:3, :3].T).as_rotvec()
    origin = target[:3, 3] if anchor is None else np.asarray(anchor, dtype=float)
    return_start = 8 + motion_seconds
    if not outbound_only and (start_hold!=2. or end_hold!=6.):
        raise ValueError('custom_holds_require_outbound_only')
    duration = start_hold + motion_seconds + end_hold if outbound_only else 14 + 2 * motion_seconds
    times = np.linspace(0, duration, round(duration / .02) + 1)
    arm = np.empty((len(times), 7))
    q = start.copy()
    hints = None
    if outbound_only and outbound_seed is not None:
        hints = np.column_stack([
            np.interp(np.clip(times-start_hold,0,motion_seconds),outbound_seed[:,0],column)
            for column in outbound_seed[:,1:].T
        ])
    reused_seeds = 0
    for i, t in enumerate(times):
        u = np.clip((t - start_hold) / motion_seconds, 0, 1)
        v = 0. if outbound_only else np.clip((t - return_start) / motion_seconds, 0, 1)
        blend = lambda x: x**3 * (10 + x * (-15 + 6*x))
        position = (target[:3, 3] + (origin - target[:3, 3]) * blend(u)
                    + displacement * (blend(u) - blend(v)))

        orientation = target[:3, :3]
        if goal_rotation is not None:
            orientation = Rotation.from_rotvec(rotation_delta * (blend(u) - blend(v))).as_matrix() @ orientation

        def error(joints):
            actual = model.forward(joints)
            rotation = Rotation.from_matrix(orientation @ actual[:3, :3].T)
            return np.r_[position - actual[:3, 3], .08 * rotation.as_rotvec()]

        if i and hints is not None and np.linalg.norm(error(hints[i])) < np.linalg.norm(error(q)):
            q = hints[i].copy()
            reused_seeds += 1
        for _ in range(12):
            iterations+=1
            residual = error(q)
            if np.linalg.norm(residual) <= 2e-8:
                break
            jacobian = model.numerical_jacobian(q)
            jacobian[3:] *= .08
            delta = jacobian.T @ np.linalg.solve(
                jacobian @ jacobian.T + 1e-6 * np.eye(6), residual)
            q = np.clip(q + delta, model.lower_bounds, model.upper_bounds)
        residual = error(q)
        if np.linalg.norm(residual[:3]) > 1e-5 or np.linalg.norm(residual[3:]) > .08 * 1e-4:
            raise RuntimeError(f'Fixed pose IK failed at {t:.2f}s')
        arm[i] = q
    velocity = np.gradient(arm, .02, axis=0)
    acceleration = np.gradient(velocity, .02, axis=0)
    # Operator removed the fixed .02/.02 reference-generation admission limits.
    # Report planned dynamics; hardware feedback/limits remain separate checks.
    logging.getLogger(__name__).info(
        'Reference peak joint velocity=%.6f rad/s, acceleration=%.6f rad/s^2',
        float(np.max(abs(velocity))), float(np.max(abs(acceleration))))
    if diagnostics is not None:
        diagnostics.update(samples=len(times),ik_iterations=iterations,
                           generation_s=time.perf_counter()-began,outbound_only=outbound_only,
                           reused_ik_seeds=reused_seeds)
    return np.c_[times, arm]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--side', choices=['left', 'right'], required=True)
    parser.add_argument('--start', type=Path, required=True, help='JSON array of seven nominal joint positions')
    parser.add_argument('--delta-mm', type=float, nargs=3, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    q = np.array(json.loads(args.start.read_text()), dtype=float)
    delta = np.array(args.delta_mm) / 1000
    model = SerialChainKinematics.from_urdf_file(ROOT / 'generated/v10_bimanual_stock_gravity.urdf', args.side)
    if q.shape != (7,) or not model.within_limits(q) or not np.isfinite(delta).all() or np.linalg.norm(delta) > .005000001:
        parser.error('Require valid joint positions and at most 5 mm translation')
    reference = plan(model, q, delta)
    with args.output.open('x') as stream:
        np.savetxt(stream, reference, delimiter=',', header='time_s,q1,q2,q3,q4,q5,q6,q7', comments='')


if __name__ == '__main__':
    main()

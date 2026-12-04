#!/usr/bin/env python3
"""Offline fixed A/B design. No ROS, CAN, controller or motion interface."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
from scipy.interpolate import CubicSpline

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics
from alignment.probe_ik import solve_probe_ik


def design(kin, seed, directions, duration=8., hold=12., dt=.02):
    """1 mm IK knots, cubic spatial spline and quintic time scaling."""
    origin = kin.forward(seed)
    rows = []
    t = 0.
    def append(q, v, a, phase):
        nonlocal t
        rows.append(dict(t=round(t, 8), phase=phase, q=q.tolist(),
                         dq=v.tolist(), ddq=a.tolist()))
        t += dt
    def holding(q, phase):
        for _ in range(round(hold/dt)):
            append(q, np.zeros(7), np.zeros(7), phase)
    holding(np.asarray(seed), 'initial_hold')
    for name, direction in directions:
        points = [np.asarray(seed)]
        for i in range(1, 21):
            points.append(solve_probe_ik(kin, points[-1],
                          origin[:3, 3] + np.asarray(direction)*.001*i, origin[:3, :3]))
        for suffix, knots in [('out', points), ('back', points[::-1])]:
            spline = CubicSpline(np.linspace(0,1,len(knots)), np.asarray(knots), axis=0)
            steps = round(duration/dt)
            for k in range(steps):
                u = k/steps
                s = 10*u**3-15*u**4+6*u**5
                sd = (30*u**2-60*u**3+30*u**4)/duration
                sdd = (60*u-180*u**2+120*u**3)/duration**2
                append(spline(s), spline(s,1)*sd,
                       spline(s,2)*sd**2+spline(s,1)*sdd, name+'_'+suffix)
            holding(knots[-1], name+'_'+suffix+'_hold')
    q = np.array([r['q'] for r in rows])
    xyz = np.array([kin.forward(p)[:3, 3] for p in q])
    dq = np.array([r['dq'] for r in rows])
    ddq = np.array([r['ddq'] for r in rows])
    # Proposed first-round operating caps, not manufacturer acceleration limits.
    proposed_v, proposed_a = .05, .02
    urdf_v = np.array([kin.robot.joint_map[n].limit.velocity for n in kin.joint_names])
    return dict(execution_allowed=False, offline_only=True, samples=rows,
                frame=kin.base_link, tool=kin.tip_link, period_sec=dt,
                duration_sec=rows[-1]['t'], seed_reference_rad=list(seed),
                joint_range_rad=np.ptp(q, axis=0).tolist(),
                excited_at_0p01rad=(np.ptp(q, axis=0)>=.01).tolist(),
                peak_velocity_rad_s=np.max(abs(dq), axis=0).tolist(),
                peak_acceleration_rad_s2=np.max(abs(ddq), axis=0).tolist(),
                joint_margin_0p02_pass=all(kin.within_limits(p,.02) for p in q),
                reference_xyz_range_m=np.ptp(xyz, axis=0).tolist(),
                reference_z_deviation_m=float(max(abs(xyz[:,2]-xyz[0,2]))),
                urdf_velocity_pass=bool(np.all(abs(dq)<=urdf_v)),
                proposed_velocity_cap_rad_s=proposed_v, proposed_acceleration_cap_rad_s2=proposed_a,
                proposed_dynamic_caps_pass=bool(np.all(abs(dq)<=proposed_v) and np.all(abs(ddq)<=proposed_a)),
                dynamic_caps_operator_approved=False,
                collision_scene_required=False,
                collision_basis='Operator declared obstacle-free tuning area on 2026-11-05; no scene modeling required for this round.',
                note='Cubic spatial spline with quintic time scaling. Sampled reference checks only; validate retained-reference start, actual envelope, code quantization, timing and hold before approval.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-dir', type=Path, required=True)
    args = p.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    urdf = ROOT/'generated/v10_bimanual_stock_gravity.urdf'
    kin = SerialChainKinematics.from_urdf_file(urdf, 'right')
    sources = [('A', ROOT/'logs/fixed_air_x20_plan_20261102_v2.json', [('x',[1,0,0]),('y',[0,1,0])]),
               ('B', ROOT/'logs/j1kp80_actual_x20_plan_20261029/plan.json', [('diagonal',[-2**-.5,2**-.5,0])])]
    for name, source, directions in sources:
        d = json.loads(source.read_text())
        seed = d['right']['command_rad'] if name=='A' else d['command_start_rad']
        result = design(kin, seed, directions)
        result.update(name=name, seed_source=str(source.relative_to(ROOT)),
                      seed_source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                      urdf_sha256=hashlib.sha256(urdf.read_bytes()).hexdigest())
        with (args.output_dir/(name+'.json')).open('x') as out:
            json.dump(result, out, indent=2, allow_nan=False)
        print(name, {k:v for k,v in result.items() if k not in ('samples',)})


if __name__ == '__main__':
    main()

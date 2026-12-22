"""Isolated archived static-control reconstruction; never a policy/controller."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import mujoco as mj
from model import make


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('original', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    original = args.original
    cfg = json.loads((original / 'config.json').read_text())
    layout = json.loads((original / 'layout.json').read_text())
    x = np.load(original / 'physics.npz', allow_pickle=False)
    assert np.all(x['ctrl'] == x['ctrl'][0]), 'Only archived constant-control diagnostic allowed'
    a = layout['block0']
    rows = []
    arrays = {}
    for variant in ('original_condim3', 'cylinder_condim6'):
        m = make(cfg)
        d = mj.MjData(m)
        d.qpos[:] = x['qpos'][0]
        d.qvel[:] = x['qvel'][0]
        d.ctrl[:] = x['ctrl'][0]
        d.time = x['time'][0]
        cylinder = m.geom('block0').id
        table = m.geom('front_table').id
        assert m.geom_condim[cylinder] == 3 and m.geom_condim[table] == 3
        friction = m.geom_friction.copy()
        if variant == 'cylinder_condim6':
            m.geom_condim[cylinder] = 6
        mj.mj_forward(m, d)
        dt = float(m.opt.timestep)
        expected_steps = int(round((x['time'][-1] - d.time) / dt))
        samples = [d.qpos.copy()]
        velocities = [d.qvel.copy()]
        times = [float(d.time)]
        dims = set()
        normal_impulse = rolling_impulse = 0.0
        other_contacts = set()
        snapshot_index = 1
        for step in range(expected_steps):
            mj.mj_step(m, d)
            for j in range(d.ncon):
                c = d.contact[j]
                pair = {int(c.geom1), int(c.geom2)}
                if cylinder not in pair:
                    continue
                if table in pair:
                    force = np.zeros(6)
                    mj.mj_contactForce(m, d, j, force)
                    dims.add(int(c.dim))
                    normal_impulse += float(force[0]) * dt
                    rolling_impulse += float(np.linalg.norm(force[4:6])) * dt
                else:
                    other_contacts.add(tuple(sorted(pair)))
            if snapshot_index < len(x['time']) and d.time >= x['time'][snapshot_index] - dt / 4:
                samples.append(d.qpos.copy())
                velocities.append(d.qvel.copy())
                times.append(float(d.time))
                snapshot_index += 1
        assert snapshot_index == len(x['time'])
        assert np.array_equal(m.geom_friction, friction)
        assert np.array_equal(d.ctrl, x['ctrl'][0])
        q = np.asarray(samples)
        positions = q[:, a:a+3]
        baseline_errors = np.linalg.norm(positions - x['qpos'][:, a:a+3], axis=1)
        rows.append(dict(
            variant=variant, physics_steps=expected_steps, timestep=dt,
            original_time_start=float(x['time'][0]), last_time=float(d.time),
            sampled_target_displacement_m=(positions[-1] - positions[0]).tolist(),
            sampled_target_displacement_norm_m=float(np.linalg.norm(positions[-1]-positions[0])),
            max_target_distance_from_original_trace_m=float(baseline_errors.max()),
            table_contact_dimensions=sorted(dims),
            integrated_table_normal_force_Ns=normal_impulse,
            integrated_rolling_torque_norm_Nms=rolling_impulse,
            other_cylinder_contact_geom_pairs=sorted(other_contacts),
            cylinder_condim=int(m.geom_condim[cylinder]),
            table_condim=int(m.geom_condim[table]),
            cylinder_friction=m.geom_friction[cylinder].tolist(),
            warnings=[dict(number=int(w.number), lastinfo=int(w.lastinfo)) for w in d.warning]))
        arrays[variant + '_qpos'] = q
        arrays[variant + '_qvel'] = np.asarray(velocities)
        arrays[variant + '_time'] = np.asarray(times)
        print(json.dumps(rows[-1]), flush=True)
    np.savez_compressed(args.output / 'pair.npz', **arrays)
    report = dict(
        original_run=original.name,
        original_sha256={name: hashlib.sha256((original / name).read_bytes()).hexdigest()
                         for name in ('config.json', 'layout.json', 'physics.npz')},
        mujoco_version=mj.__version__, results=rows, model_calls=0,
        original_saved_state_limit='qacc_warmstart and full integration state unavailable; reconstruction is not exact restart.',
        interpretation='Single parameter diagnostic with original coefficients, not material calibration, safe control, autonomous benefit or production adoption. '
                       'Compare baseline reconstruction error before attributing differences. Original D05/A10 and all protection/grades unchanged.')
    (args.output / 'audit.json').write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()

"""Fixed original queries, alternative established local solver, no dispatch."""
import hashlib
import inspect
import json
import os
from pathlib import Path
import sys
import time

import mujoco as mj
import numpy as np
import scipy
from scipy.spatial.transform import Rotation
from backend import target
from model import make
import plan


def main(root):
    root = Path(root)
    cfg = json.loads((root / 'config.json').read_bytes())
    m = make(cfg)
    rows = []
    original_solver = plan.least_squares
    original_ik = inspect.getsource(plan.Planner.ik)
    for turn in (25, 96):
        file = root / f'{turn}.response.json'
        call, = json.loads(file.read_bytes())['choices'][0]['message']['tool_calls']
        assert call['function']['name'] == 'check_motion'
        args = json.loads(call['function']['arguments'])
        bodyfile = root / (args['snapshot_id'] + '.body.json')
        body = json.loads(bodyfile.read_bytes())['measurement']
        d = mj.MjData(m)
        for name, value in zip(body['joints']['name'], body['joints']['position']):
            d.qpos[m.joint(name).qposadr[0]] = value
        mj.mj_forward(m, d)
        T = plan.fk(d)
        assert np.allclose(T[:3, 3], body['tcp_m'], rtol=0, atol=1e-12)
        assert np.allclose(T[:3, :3], Rotation.from_quat(body['quat_xyzw']).as_matrix(), rtol=0, atol=1e-12)
        nominal = target(T, args)
        impossible = T.copy()
        impossible[0, 3] += 100.0
        for label, goal in (('original_request', nominal), ('identity_positive', T),
                            ('100m_negative', impossible)):
            for method in ('dogbox', 'trf'):
                captured = {}

                def solver(*a, **kw):
                    assert kw['method'] == 'dogbox' and kw['max_nfev'] == 90
                    assert kw['gtol'] == 2e-9
                    kw['method'] = method
                    sol = original_solver(*a, **kw)
                    captured.update(nfev=int(sol.nfev), status=int(sol.status),
                                    solver_success=bool(sol.success),
                                    weighted_residual_norm=float(np.linalg.norm(sol.fun)),
                                    position_residual_m=float(np.linalg.norm(sol.fun[:3])),
                                    orientation_residual_rad=float(np.linalg.norm(sol.fun[3:])/.16),
                                    jacobian_singular_values=np.linalg.svd(sol.jac, compute_uv=False).tolist(),
                                    max_nfev=kw['max_nfev'], gtol=kw['gtol'])
                    return sol

                planner = plan.Planner(m)
                plan.least_squares = solver
                started = time.perf_counter()
                try:
                    result = planner.ik(goal, d.qpos[9:16].copy())
                finally:
                    plan.least_squares = original_solver
                elapsed = time.perf_counter() - started
                accepted = result is not None
                assert accepted == (captured['weighted_residual_norm'] < .0001)
                if label == 'identity_positive':
                    assert accepted
                if label == '100m_negative':
                    assert not accepted
                rows.append(dict(turn=turn, query=label, method=method, accepted=accepted,
                                 elapsed_s=elapsed, result=None if result is None else result.tolist(),
                                 numerical=captured, request_sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
                                 body_sha256=hashlib.sha256(bodyfile.read_bytes()).hexdigest()))
        assert d.time == 0
    result = dict(contributor='Monitor', original_run=root.name, rows=rows,
                  scipy_version=scipy.__version__,
                  planner_ik_source_sha256=hashlib.sha256(original_ik.encode()).hexdigest(),
                  scipy_solver_file=inspect.getfile(original_solver),
                  scipy_solver_sha256=hashlib.sha256(Path(inspect.getfile(original_solver)).read_bytes()).hexdigest(),
                  source='SciPy optimize.least_squares, existing installed dependency; method-only substitution',
                  documentation='https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html',
                  model_calls=0, physics_integrations=0, action_dispatches=0,
                  scope='Read-only fixed original two-query comparison. Identical original residual, bounds, '
                  'seed, 90-nfev optimizer budget and acceptance threshold; only established local algorithm varies. '
                  'No universal unreachability proof, collision/path/payload validation, rollout, automatic retry, '
                  'online change or autonomous benefit. Current A16 untouched. Not a proposal to impose a cognition budget.')
    Path(os.environ['R04_OUTPUT'], 'audit.json').write_text(json.dumps(result, indent=2))
    print('fixed original local solver comparison saved; no dynamics or online change')


if __name__ == '__main__':
    main(sys.argv[1])

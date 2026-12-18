"""Offline only: native MuJoCo solved contacts, before integration.
Caller supplies the closed set of body ids for one target, role map and solve time.
"""
import numpy as np


def record(mj, m, d, bodies, roles, target, solve_s):
    if not bodies or not target or set(bodies).intersection(roles) or not np.isfinite(solve_s):
        raise ValueError('ambiguous identity')
    out = []
    for i, c in enumerate(d.contact[:d.ncon]):
        g = tuple(map(int, c.geom))
        if min(g) < 0:
            raise ValueError("flex contact not supported")
        a,b = map(int, m.geom_bodyid[list(g)])
        if (a in bodies) == (b in bodies):
            continue
        other = b if a in bodies else a
        role = roles.get(other, 'other')
        if role not in ('table','hand','other'):
            raise ValueError('unknown partner role')
        force = None
        sign = -1 if a in bodies else 1
        if c.efc_address >= 0 and not c.exclude:
            local = np.zeros(6)
            mj.mj_contactForce(m,d,i,local)
            force = (sign * c.frame.reshape(3,3).T @ local[:3]).tolist()
            if not np.isfinite(force).all():
                raise ValueError('invalid solved force')
        out.append(dict(geom=g, body=[a,b], role=role, point_m=c.pos.tolist(),
                        on_target_normal=(sign*c.frame[:3]).tolist(),
                        gap_m=float(c.dist), address=int(c.efc_address), force_N=force))
    return dict(target=target, solve_s=float(solve_s), frame='world', contacts=out)


def channels(row, up):
    """Signed vertical reaction is distinct from summed contact magnitudes."""
    up = np.asarray(up,float)
    if up.shape != (3,) or not np.isclose(np.linalg.norm(up),1):
        raise ValueError('expected unit up')
    if row.get('contacts') is None:
        return None
    forces = np.zeros((3,3))
    compression = 0.
    for c in row['contacts']:
        if c['force_N'] is None:
            continue  # inactive, geometry retained
        forces[['hand','table','other'].index(c['role'])] += c['force_N']
        if c['role']=='hand':
            compression += np.dot(c['force_N'],c['on_target_normal'])
    return np.r_[forces@up, compression]

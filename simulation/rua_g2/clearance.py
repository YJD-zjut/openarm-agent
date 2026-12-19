"""Independent conservative separation along box axes from archived actual qpos.
Zero lower bound says nothing about contact. No control inputs or permission."""
import numpy as np
import mujoco as mj
from model import make,read
from plan import PADS


def box_bound(vertices, half):
    # Separating plane gaps, not the min distance of discrete vertices.
    gaps = np.maximum(vertices.min(axis=0)-half,-half-vertices.max(axis=0))
    return float(np.linalg.norm(np.maximum(gaps,0)))


def archived(p):
    m = make(read(p/'config.json'))
    d = mj.MjData(m)
    a = np.load(p/'physics.npz')
    t = a['time']
    stages = read(p/'stages.json')
    end = next((s['finished_time'] for s in reversed(stages)
                if s['label']=='release' and 'finished_time' in s),None)
    if not end or not any(t>=end):
        return None
    mesh = {}
    for name in PADS|{'openarm_right_hand_collision'}:
        g = m.geom(name)
        if g.type[0]!=mj.mjtGeom.mjGEOM_MESH:
            raise ValueError(name)
        k = g.dataid[0]
        start = m.mesh_vertadr[k]
        mesh[g.id] = m.mesh_vert[start:start+m.mesh_vertnum[k]]
    gaps = {n:[] for n in ['front_table','block0','block1']}
    for q in a['qpos'][t>=end]:
        d.qpos[:] = q
        mj.mj_fwdPosition(m,d)
        R = d.geom_xmat.reshape(-1,3,3)
        points = [v@R[i].T+d.geom_xpos[i] for i,v in mesh.items()]
        for name,series in gaps.items():
            g = m.geom(name)
            if g.type[0]!=mj.mjtGeom.mjGEOM_BOX:
                raise ValueError(name)
            series.append(min(box_bound((v-d.geom_xpos[g.id])@R[g.id],g.size) for v in points))
    return {n:dict(samples=len(x),min_mm=min(x)*1000,last_mm=x[-1]*1000,
                   not_separated_on_box_axes=x.count(0)) for n,x in gaps.items()}

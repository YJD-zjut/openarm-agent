"""A16 read-only counterexamples to single-seed IK; never authorize a path."""
import hashlib
import json
import os
from pathlib import Path
import sys

import mujoco as mj
import numpy as np
from scipy.spatial.transform import Rotation
from backend import target
from model import make
from plan import Planner, fk


def main(root):
    assert root.name == '4c51a835d1ab49c98b7a7f71f49f4da4'
    hashes = {}
    def read(name):
        b = (root/name).read_bytes()
        hashes[name] = hashlib.sha256(b).hexdigest()
        return json.loads(b)

    for f in ('backend.py','plan.py','model.py'):
        data = (root.parents[1]/f).read_bytes()
        assert data == Path(f).read_bytes()
        hashes['source/'+f] = hashlib.sha256(data).hexdigest()
    m = make(read('config.json'))
    planner = Planner(m)
    seeds = {'midpoint': m.jnt_range[9:16].mean(axis=1)}
    rows = []
    for c in read('events.json')['calls']:
        if c['tool']!='check_motion':
            continue
        i = c['i']
        call, = read(f'{i}.response.json')['choices'][0]['message']['tool_calls']
        assert call['id']==c['id'] and call['function']['name']==c['tool']
        a = json.loads(call['function']['arguments'])
        sid = a['snapshot_id']
        b = read(sid+'.body.json')['measurement']
        d = mj.MjData(m)
        for name,v in zip(b['joints']['name'], b['joints']['position'], strict=True):
            d.qpos[m.joint(name).qposadr[0]] = v
        mj.mj_forward(m,d)
        T = fk(d)
        assert np.allclose(T[:3,3], b['tcp_m'], atol=1e-12,rtol=0)
        assert np.allclose(T[:3,:3], Rotation.from_quat(b['quat_xyzw']).as_matrix(), atol=1e-12,rtol=0)
        goal = target(T,a)
        q = d.qpos[9:16].copy()
        original = planner.ik(goal,q)
        feasible = c['result'].get('feasible') is True
        assert feasible == (original is not None)
        row = dict(turn=i,snapshot=sid,original_ik=feasible,goal=goal.tolist(),tested=[])
        if feasible:
            assert np.allclose(goal,c['result']['goal_tcp'],atol=1e-12,rtol=0)
        else:
            assert c['result']['error']=='ik_unreachable'
            for key,seed in seeds.items():
                if key==sid:
                    continue
                row['tested'].append(key)
                alt = planner.ik(goal,seed)
                if alt is None:
                    continue
                d.qpos[9:16]=alt
                mj.mj_forward(m,d)
                actual=fk(d)
                pos=float(np.linalg.norm(actual[:3,3]-goal[:3,3]))
                angle=float(Rotation.from_matrix(actual[:3,:3]@goal[:3,:3].T).magnitude())
                assert np.hypot(pos,.16*angle)<.0001
                row.update(seed=key,q=alt.tolist(),position_m=pos,angle_rad=angle,
                           max_delta_rad=float(np.max(abs(alt-q))))
                break
        assert d.time==0 and planner.test.time==0
        seeds[sid]=q
        rows.append(row)
    assert len(rows)==96 and sum(r['original_ik'] for r in rows)==5
    summary=dict(run=root.name,original_queries=len(rows),snapshots=len(seeds)-1,
                 alternatives=sum(len(r['tested']) for r in rows),
                 counterexample_turns=[r['turn'] for r in rows if 'seed' in r],
                 scope='Endpoint IK only. No collision, payload, path or execution claim.')
    print(summary)
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(dict(**summary,rows=rows,hashes=hashes),indent=2))


if __name__=='__main__':
    main(Path(sys.argv[1]))

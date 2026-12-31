"""Historical endpoint study, followed by explicit scratch approximation of payload sweeps."""
import json
import os
import sys
from pathlib import Path
from time import perf_counter
import numpy as np
from scipy.spatial.transform import Rotation

from backend import target, put
from model import make, pose
from plan import Planner, mj, fk
from .upstream import Chain, connect, sha


def read(file):
    return json.loads(file.read_bytes())


def scene(path, op, q, d, planner, case):
    # The original T_hand_object was not logged at 1 kHz. Use the exact recorded
    # robot pose, and compare both neighbouring 10 ms quaternion/position samples
    # at the *latch*, never use the layout's initial XYZ or a simulator attach.
    stages = read(path/'stages.json')
    at = op['actual_before']['sim_time']
    close = max(s['finished_time'] for s in stages if s['label']=='close' and s['finished_time']<at)
    with np.load(path/'physics.npz') as z:
        t = z['time']
        j = int(np.argmin(abs(t-at)))
        a = int(np.searchsorted(t,close))
        k = a if case=='right' else a-1
        assert 0<=k<len(t) and abs(t[k]-close)<.010001 and abs(t[j]-at)<.010001
        d.qpos[:] = z['qpos'][k]
        mj.mj_forward(planner.m,d)
        layout = read(path/'layout.json')
        pads = ('openarm_right_left_finger_collision','openarm_right_right_finger_collision')
        from plan import contact_name
        pairs = [set(contact_name(planner.m,g) for g in c.geom) for c in d.contact]
        name, = (n for n in layout if all({p,n} in pairs for p in pads))
        addr = layout[name]
        body = d.body("object"+name[5:])
        rel = np.linalg.inv(fk(d)) @ pose(body.xpos,body.xmat.reshape(3,3))
        planner.payload = (addr,rel)
        planner.allowed = name
        d.qpos[:] = z['qpos'][j]
        d.qpos[:18] = q
        mj.mj_forward(planner.m,d)
        return dict(target=name, latch_s=close, sample_s=t[k], scene_s=t[j], carry_s=at, rel=rel.tolist())


def evaluate(path, indices, job=None):
    cfg = read(path/'config.json')
    ops = read(path/'operations.json')
    m = make(cfg)
    solver = Chain(m)
    if not job:
        geom = {v['result'].get('operation_number'):v['result']['placement_geometry']
                for v in read(path/'events.json')['calls'] if v['tool']=='place_on_support'
                and 'placement_geometry' in v['result'] and 'operation_number' in v['result']}
    else:
        geom = {x['answer']['operation_number']+1:x['answer']['geometry']
                for x in read(job/'study.json')['outputs'] if x['tool']=='check_placement'}
    result = []
    for i in indices:
        op = ops[i-1]
        assert not op['halted'] and op['operation_number']==i
        q = np.array(op['actual_before']['joint_state']['position'])
        start = q[9:16].copy()
        T = np.array(op['actual_before']['tcp_pose']['T_base_tcp'])
        assert np.max(abs(solver.pose(start)-T))<1.e-9
        row = dict(operation=i, run=path.name, request=op['intent'], original=op.get('reason',op['status']),
                   start=start.tolist(), endpoint=[], sweep=[], attempt_id=op['attempt_id'])
        candidates = []
        if op['tool']=='place_on_support':
            v = geom[i]
            for delta in [0,10,-10,20,-20,30,-30,45,-45]:
                R = Rotation.from_euler("z",delta,degrees=True).as_matrix() @ T[:3,:3]
                candidates.append((delta, *[pose([*v['requested_xy'],z],R) for z in v['high_low_tcp_z']]))
        else:
            candidates.append((None,target(T,op['intent']),None))
        original = Planner(m)
        options = []
        for yaw, high, low in candidates:
            a = perf_counter()
            goal = original.ik(high,start)
            t = perf_counter()
            sol = solver.solutions(high,start)
            low_sol = solver.solutions(low,start) if low is not None else []
            item = dict(yaw=yaw, high=high.tolist(), low=None if low is None else low.tolist(),
                        legacy_high=None if goal is None else goal.tolist(), kdl_high=sol,kdl_low=low_sol,
                        original_high_s=t-a,kdl_both_s=perf_counter()-t)
            row['endpoint'].append(item)
            for high_q in ([goal] if goal is not None else [])+[np.array(v['q']) for v in sol]:
                if low is None:
                    options.append((yaw,high_q,None))
                elif low_sol:
                    options.append((yaw,high_q,np.array(min(low_sol,key=lambda v:np.linalg.norm(high_q-v['q']))['q'])))
        for case in ['left','right']:
            p = Planner(m)
            d = mj.MjData(m)
            sample = scene(path,op,q,d,p,case)
            direct = 0
            tests = []
            for yaw,u,b in options:
                p.support=False
                bad = p.check(d,[start,u])
                test = dict(yaw=yaw,carry=bad[:1])
                if not bad:
                    direct += 1
                    if b is not None:
                        p.support=True
                        test['lower'] = p.check(d,[u,b])[:1]
                tests.append(test)
            sample.update(options=len(options),direct=direct,tests=tests)
            if options:
                p.support=False
                sample['rrt'] = connect(p,d,start,options[0][1])
            row['sweep'].append(sample)
        row['max_fk_error'] = solver.fk_diff
        result.append(row)
        print(path.name[:7],i,row['original'],sum(e['legacy_high'] is not None for e in row['endpoint']),
              [(len(v['kdl_high']),len(v['kdl_low'])) for v in row['endpoint']],
              [(s['direct'],s.get('rrt',{}).get('status')) for s in row['sweep']],flush=True)
    return result


if __name__=='__main__':
    old,positive = map(Path,sys.argv[1:])
    other = Path('runs')/read(positive/'study.json')['run']
    assert old.name=='88e0119aa70e485090218be3a3aa1532' and other.name=='b2017d59c13f4c50baa3f3a6a67f5731'
    out = Path(os.environ["R04_OUTPUT"])
    put(out/'inputs.json',{str(p/f):sha(p/f) for p in (old,other)
        for f in ('operations.json','physics.npz','stages.json','layout.json','config.json')} |
        {str(p):sha(p) for p in (old/'events.json',positive/'study.json')})
    put(out/'E5.json',evaluate(old,[9,10,11,12]))
    put(out/'A12.json',evaluate(other,[2,4],positive))

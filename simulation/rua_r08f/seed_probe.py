"""F095. Fixed snapshots; exercise the inherited Sim search without constructing a session.

Exact scene is for original offline collision validation only. No solver gets an
object pose. Use the D415 region the actor actually received, not nominal poses.
"""
import json
import os
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import numpy as np
from backend import Sim
from general09 import Body
from model import axes, make, mj, pose
from plan import Planner, Rot
from rua_r08m.foundation.upstream import Chain, library
from .episode_check import check


def inputs(tag):
    base=Path('rua_r08f')/('OF'+tag)
    directory=Path('runs')/json.loads((base/'report.json').read_bytes())['run']
    hashes={n:h for h,n in (l.split('  ',1) for l in (base/'originals.sha256').read_text().splitlines())}
    def raw(file):
        name=directory/file
        check(sha256(name.read_bytes()).hexdigest()==hashes[str(name)],file)
        return name
    wire=json.loads(raw('1.request.json').read_bytes())
    entry=next(json.loads(m['content']) for m in wire['messages'] if m['role']=='tool' and 'surfaces' in m['content'])
    cfg=json.loads(raw('config.json').read_bytes())
    ref=json.loads(raw('candidates.json').read_bytes())
    with np.load(raw('physics.npz')) as states:
        i,=np.nonzero(np.isclose(states['time'],.45,atol=1e-9,rtol=0))[0]
        q=states['qpos'][i]
    check(np.array_equal(q[9:16],ref[0]['seed']) and entry['snapshot_id']==ref[0]['snapshot_id'],'seed/source')
    return cfg,entry['snapshot_id'],entry['surfaces']['d415'],q,ref


def body(cfg,sid,q):
    b=object.__new__(Body)  # do not run the 450-step Sim initializer
    b.cfg=cfg
    b.m=make(cfg)
    b.snap=sid
    b.d=mj.MjData(b.m)
    b.d.qpos[:]=q
    mj.mj_forward(b.m,b.d)
    b.planner=Planner(b.m)
    b.search_rng=np.random.default_rng(cfg['search_seed'])
    b.candidates=[]
    b.plans={}
    b.view_plans={}
    return b


def batch(b,item):
    prior=len(b.candidates)
    begin=perf_counter()
    try:
        result=Sim.prepare_grasp_preview(b,item=item,alternatives=True)
        opts=[x['yaw_deg'] for x in result['options']]
    except ValueError as exc:
        if str(exc)!='candidate_search_exhausted':raise
        opts=[]
    elapsed=perf_counter()-begin
    rows=b.candidates[prior:]
    return dict(seconds=elapsed,count=len(rows),by_stage=Counter(r['stage'] for r in rows),
                clear_yaws=opts,rows_sha256=sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest())


def kdl(b,item):
    # Same insertion, pose family and 81 mm approach as Sim, fit_wrist=False.
    check(not b.cfg.get('predict09'),'ordinary preview only')
    start=perf_counter()
    chain=Chain(b.m)
    center=np.asarray(item['top'])-axes[:,2]*getattr(b,'insertion',.010)
    q0=b.d.qpos[9:16].copy()
    records=[]
    for yaw in b.orientations(item):
        R=axes@Rot.from_euler('ZX',[item['yaw']+np.deg2rad(yaw),np.pi]).as_matrix()
        goal=pose(center,R)
        raised=pose(center+axes[:,2]*.081,R)
        candidates=chain.solutions(goal,q0)
        count=Counter()
        hits=[]
        for p in candidates:
            # All candidates are re-run through the old solver and sampled sweep.
            q=b.planner.ik(goal,np.array(p['q']))
            if q is None:
                count['contact_ik']+=1
                continue
            u=b.planner.ik(raised,q)
            if u is None:
                count['approach_ik']+=1
                continue
            if b.planner.check(b.d,[q0,u,u,q,u]):
                count['collision']+=1
                continue
            count['clear']+=1
            hits.append(dict(seed=p['seed'],residual=p['error'],joint_travel_rad=float(np.linalg.norm(u-q0))))
        records.append(dict(yaw=yaw,returned=len(candidates),by_stage=count,clear=hits))
    return dict(seconds=perf_counter()-start,max_fk_delta=chain.fk_diff,records=records,
                clear_yaws=[r['yaw'] for r in records if r['clear']])


def probe():
    library()
    cfg,sid,items,q,initial=inputs('088')
    cfg2,sid2,items2,q2,both=inputs('090')
    check(cfg==cfg2 and items==items2 and np.array_equal(q,q2),'physical initial state/evidence')
    check(mj.mj_versionString()=='3.6.0' and len(items)==2,'build')
    out=[]
    for index,item in enumerate(items):
        b=body(cfg,sid,q)
        first=batch(b,item)
        if index==0:
            check(json.loads(json.dumps(b.candidates))==initial,'first batch fidelity')
        second=batch(b,item)
        if index==0:
            check(json.loads(json.dumps(b.candidates))==[dict(r,snapshot_id=sid) for r in both],
                  'both batches after removing snapshot name')
        contrast=kdl(b,item)
        check(not b.d.time and np.array_equal(b.d.qpos,q),'physical mutation')
        out.append(dict(index=index,item=item,first=first,second=second,kdl=contrast))
    return dict(inputs=['OF088','OF090'],snapshots=[sid,sid2],native_yellow_rows=[len(initial),len(both)],
                results=out,scope='Static proposal and original sampled collision checks only; no placement, controller or outcome.',
                code_source=sha256(Path(__file__).read_bytes()).hexdigest(),
                build=json.loads((Path(os.environ['R04_OUTPUT'])/'components.json').read_bytes())['packages'])


if __name__=='__main__':
    print(json.dumps(probe(),allow_nan=False,ensure_ascii=False,indent=1))

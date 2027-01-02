"""Closed-run proof for the optional servo comparison."""
from hashlib import sha256
import gzip,json
from pathlib import Path
import numpy as np


def commands(step,ref,u,clock,time,ctrl):
    mode=ref['descent']
    n=ref['reference_ms']
    assert mode in ('full','half','wait') and ref['source']=='offset_ruckig'
    assert ref.get('prior_sweep_refusals',[])=={'full':[],'half':['full'],'wait':['full','half']}[mode]
    assert ref['additional_sweep_nodes']==n+2 and step['duration_ms']==n
    assert len(u)==len(clock) and u.shape==(len(u),7) and np.isfinite(u).all()
    if 'finished_time'in step:
        assert len(u)==n+450
    if len(u)>=n:
        assert sha256(u[:n].astype('<f8').tobytes()).hexdigest()==ref['arm_reference_sha256']
        assert np.array_equal(u[n-1],step['q_goal']) and (u[n:]==u[n-1]).all()
    i,j=np.intersect1d(time,clock+.001,return_indices=True)[1:]
    assert len(i)>=len(u)//10 and np.array_equal(ctrl[i,8:15],u[j])
    return dict(mode=mode,command_samples=len(u),bound_controls=len(i),full_reference_seen=len(u)>=n,
                prior_refusals=ref.get('prior_sweep_refusals',[]),offset_ms=ref['offset_ms'])


def verify(path):
    path=Path(path)
    info=json.loads((path/'solve-capture.json').read_bytes())
    fingerprint=json.loads((path/'solve-writer.json').read_bytes())
    assert all(info[k]==v for k,v in fingerprint.items())
    count=len(json.loads((path/'layout.json').read_bytes()))
    assert info['rows']==info['steps']*count and count
    with gzip.open(path/'solve.jsonl.gz') as f:
        # Cross-check the generated stream length as well as both sides of
        # the capture. Existing solve audit independently verifies its content.
        rows=sum(1 for _ in f)
    assert rows==info['rows']>0
    stages=json.loads((path/'stages.json').read_bytes())
    names=set()
    results=[]
    with np.load(path/'physics.npz',allow_pickle=False) as f:
        t,ctrl=f['time'],f['ctrl']
    assert info['steps']//10==len(t)
    for i,s in enumerate(stages):
        if s['label']!='lower':continue
        p=path/f'lower-arm-{i}.npy'
        names.add(p)
        u=np.load(p,allow_pickle=False)
        clock=np.load(path/s['slide_reference']['trace'],allow_pickle=False)[:,0]
        results.append(dict(stage=i,**commands(s,s['retiming'],u,clock,t,ctrl)))
    assert set(path.glob('lower-arm-*.npy'))==names
    return dict(capture=info,lower=results)

"""Offline G-M04. FK from recorded states only. No steps, no authority."""
import json, gzip
from pathlib import Path
import mujoco as mj
import numpy as np
from model import make, read, WS
from plan import fk, PADS
from rua_e.tasks import task
from evaluate import evaluate

def report(p):
    cfg=read(p/'config.json')
    case,goal=cfg['case'].split('-')
    expected,_,i,_=task(case,goal)
    if expected!=cfg:
        raise ValueError('fixture mismatch')
    block='block'+str(i)
    addr=read(p/'layout.json')[block]
    old=evaluate(p)['objects'][i]
    out=dict(strict=old['placed'] if goal=='place' else old['held'],
             observed_peak_lift_mm=old['max_lift_m']*1000,
             zone_error_m=old['zone_error_m'], zone15mm=None if goal!='place' else old['zone_error_m']<=.015)
    stages=read(p/'stages.json')
    releases=[s for s in stages if s['label']=='release' and 'finished_time' in s]
    out['complete_release_segments']=len(releases)
    if not releases:
        return out
    t0=releases[-1]['finished_time']
    physics=np.load(p/'physics.npz')
    t=physics['time']
    q=physics['qpos']
    c=read(p/'contacts.json')
    if len(t)!=len(q) or len(q)!=len(c) or not np.all(np.diff(t)>0):
        raise ValueError('clock mismatch')
    start=int(np.searchsorted(t,t0))
    out['collision_stop']=(p/'collision.json').exists()
    if out['collision_stop']:
        out['collision']=read(p/'collision.json')
    out['halted']=any(op.get('halted') for op in read(p/'operations.json'))
    if (p/'solve.jsonl.gz').exists():
        first=last=None
        hand=other=total=0
        last_hand=None
        lo=hi=None
        with gzip.open(p/'solve.jsonl.gz') as f:
            for row in map(json.loads,f):
                if row['target']!=block or row['solve_s']<t0:
                    continue
                if row['run']!=p.name or (last is not None and row['solve_s']!=last):
                    raise ValueError('wrong solve stream')
                if first is None:
                    first=row['solve_s']
                last=row['post_s']
                contacts=row['contacts']
                if any(c['role']=='hand' for c in contacts):
                    hand+=1
                    last_hand=dict(solve_s=row['solve_s'],post_s=row['post_s'],contacts=[
                        {k:c[k] for k in ('geom','force_N','gap_m')} for c in contacts if c['role']=='hand'])
                other+=any(c['role']=='other' for c in contacts)
                z=sum(c['force_N'][2] for c in contacts if c['role']=='table' and c['force_N'] is not None)
                lo=z if lo is None else min(lo,z)
                hi=z if hi is None else max(hi,z)
                total+=1
        out.update(last_hand=last_hand,first_solve_s=first,last_postsolve_s=last,solve_count=total,
                   table_N_range=[lo,hi],hand_contact_solves=hand,other_contact_solves=other)
    out.update(release_s=t0,post_samples=len(t)-start)
    if start+1>=len(t):
        return out
    m=make(cfg)
    d=mj.MjData(m)
    dist=[]
    table=[]
    pads=[]
    for j in range(start,len(t)):
        d.qpos[:]=q[j]
        mj.mj_kinematics(m,d)
        pos=q[j,addr:addr+3]
        dist.append(float(np.linalg.norm(fk(d)[:3,3]-pos)))
        partners={n for pair in c[j] if block in pair for n in pair if n!=block}
        table.append(partners=={'front_table'})
        pads.append(bool(partners & PADS))
    w=read(p/'window.json') if (p/'window.json').exists() else None
    out.update(first_post_s=float(t[start]),last_post_s=float(t[-1]),
               decision_end_s=w['T1']['t'] if w else None, interruption=w['interrupted'] if w else 'unknown',
               table_only=sum(table), pad_samples=sum(pads), gap_start_m=dist[0],
               gap_min_m=min(dist), gap_end_m=dist[-1],
               gap_growing_intervals=int(sum(np.diff(dist)>0)),
               post_object_max_displacement_m=float(np.max(np.linalg.norm(q[start:,addr:addr+3]-q[start,addr:addr+3],axis=1))))
    return out


if __name__=='__main__':
    root=WS/'FM-01'
    for tag,row in read(root/'ledger.json').items():
        if 'layers' in row:
            print(json.dumps(dict(tag=tag,**report(root/'runs'/row['folder'])),allow_nan=False))

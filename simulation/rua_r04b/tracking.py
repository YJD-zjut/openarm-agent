"""Read-only FK at synchronous ctrl/qpos trace times and independent substep support."""
from pathlib import Path
import numpy as np
import json,os,gzip
from model import make,mj
from plan import TCP,PADS
o=Path(os.environ['R04_OUTPUT'])
read=lambda f:json.loads(f.read_bytes())
for case in ('05B','05D','07A','07C','23A','23B','27A','27B'):
    root=Path('runs')/(o.parent/('R04M-RB'+case)/'log').read_text().split()[1]
    cfg=read(root/'config.json')
    target='block1' if cfg['case'].startswith('E02') else 'block0'
    m=make(cfg)
    a,b=mj.MjData(m),mj.MjData(m)
    trace=np.load(root/'physics.npz')
    flags=[];errors=[]
    for q,u,pairs in zip(trace['qpos'],trace['ctrl'],read(root/'contacts.json'),strict=True):
        names={x for pair in pairs if target in pair for x in pair}
        flags.append(PADS<=names and 'front_table' not in names)
        a.qpos[:]=b.qpos[:]=q
        b.qpos[np.r_[0:7,9:16]]=u[np.r_[0:7,8:15]]
        for d in (a,b):mj.mj_forward(m,d)
        diff=np.linalg.norm(a.geom_xpos-b.geom_xpos,axis=1)
        errors.append([float(diff.max()),float(np.linalg.norm(a.body(TCP).xpos-b.body(TCP).xpos))])
    press=[]
    for r in map(json.loads,gzip.open(root/'solve.jsonl.gz')):
        if r['target']==target:
            press.append(max([0]+[-x['gap_m'] for x in r['contacts'] if x['role']=='table']))
    stages=read(root/'stages.json')
    summary=[]
    for s in stages:
        k=int(round(s['initial_time']*1000));end=int(round(s.get('finished_time',len(press)/1000)*1000))
        summary.append([s['label'],press[k],max(press[k:end]),press[end-1]])
    print(case,sum(flags[-100:]),np.round(np.max(errors,axis=0)*1000,2),[(x,round(y*1000,4))for x,_,y,_ in summary if x in ('lift','lower','release')])
    (o/(case+'.json')).write_text(json.dumps(dict(run=root.name,raw_bilateral_no_table_last100=sum(flags[-100:]),
        stages_start_peak_end_overlap_m=summary,full_geom_and_tcp_m=errors,times_s=trace['time'].tolist())))

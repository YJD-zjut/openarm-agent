"""Support and opposing pad contact history for the engine contrast. No re-integration."""
from pathlib import Path
import json,os,gzip
import numpy as np
from model import make
from plan import PADS
out=Path(os.environ['R04_OUTPUT'])
for tag in 'ABCD':
    job=out.parent/('R04M-RB73'+tag)
    assert (job/'exit').read_text().split()[-1]=='0'
    root=Path('runs')/(job/'log').read_text().split()[1]
    read=lambda n:json.loads((root/(n+'.json')).read_bytes())
    engine=read('engine')
    cfg=read('config')
    assert engine['case']==cfg['case'][:3] and bool(engine['enable']&engine['bit'])==(tag in 'BD')
    m=make(cfg)  # geometry names only
    with (out/(tag+'.tsv')).open('w') as f:
        print('t_s','support_gap_mm','table_z_N','hand_z_N','sum_hand_normal_N','both','neighbor_displacement_mm',sep='\t',file=f)
        rows=[]
        for r in map(json.loads,gzip.open(root/'solve.jsonl.gz')):
            assert root.name==r['run']
            if r['target']=='block0':
                if r['solve_s']==0:origin=np.array(r['xyz_m'])
                disp=np.linalg.norm(r['xyz_m']-origin)*1000
                t=r['solve_s']
                continue
            assert r['target']=='block1' and t==r['solve_s']
            table=[c for c in r['contacts'] if c['role']=='table']
            hand=[c for c in r['contacts'] if c['role']=='hand']
            both=PADS<={m.geom(g).name for c in hand for g in c['geom']}
            row=[t,min((c['gap_m']*1000 for c in table),default=np.nan),
                 sum(c['force_N'][2] for c in table),sum(c['force_N'][2] for c in hand),
                 sum(np.dot(c['on_target_normal'],c['force_N']) for c in hand),int(both),disp]
            rows.append(row)
            print(*row,sep='\t',file=f)
    a=np.array(rows)
    assert np.allclose(np.diff(a[:,0]),engine['dt'])
    print(tag,len(a),'min gap mm',np.nanmin(a[:,1]),'peak summed hand normal N',max(a[:,4]),
          'last 100 ms both without table',sum(np.isnan(a[-100:,1]) & (a[-100:,5]==1)),
          'mean hand z last100 N',np.mean(a[-100:,3]),'neighbor max mm from first solve',max(a[:,6]))

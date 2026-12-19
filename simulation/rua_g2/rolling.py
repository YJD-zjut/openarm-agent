"""Locate target motion with respect to action, hand and last table reaction."""
import sys,gzip,json
from pathlib import Path
import numpy as np
from rua_f.loads import channels
from model import axes,read,table,half

for p in map(Path,sys.argv[1:]):
    with gzip.open(p/'solve.jsonl.gz') as f:
        rows=[r for r in map(json.loads,f) if r['target']=='block0']
    xyz=np.array([r['xyz_m'] for r in rows])
    t=np.array([r['solve_s'] for r in rows])
    table_samples=np.flatnonzero([channels(r,[0,0,1])[1]>0 for r in rows])
    end=table_samples[-1]
    before=read(p/'stages.json')[0]['initial_time']
    at=np.searchsorted(t,before)
    normal=axes[:,2]
    print(p.name,'table normal',normal,'gravity tangent',np.array([0.,0.,-9.81])+9.81*normal*normal[2])
    print('first movement command',before,'post-initial displacement mm',(xyz[at]-xyz[0])*1000,
          'prior 100ms delta mm',1000*(xyz[at]-xyz[at-100]))
    print('last positive table reaction',t[end],'table frame', (xyz[end]-table)@axes,'half',half)
    print('stage times',[(s['label'],s['finished_time']) for s in read(p/'stages.json')])
    print('hand geometry samples',sum(any(c['role']=='hand' for c in r['contacts']) for r in rows),
          'final solver z',xyz[-1,2],'last call',read(p/'developer.json')['calls'][-1]['result']['error'])

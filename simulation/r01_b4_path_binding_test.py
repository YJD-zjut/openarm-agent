import json
from pathlib import Path
from unittest.mock import patch
import mujoco as mj
import numpy as np
from r01_shadow import Static,archived
from r01_b2 import paths_of
from r01_b4_archive import audit
from r01_b4_proposal import prepare
from r01_b4_path_binding import bind
root=Path('../../R01')
p,rows,states=archived(root,'K1')
s=Static(p/'actual.xml')
s.reset(states[9,1:1+s.m.nq])
e=next(json.loads(x) for x in (p/'69aeca7ecf7c49219fa915a7ef094ffd.jsonl').read_text().splitlines() if json.loads(x).get('kind')=='sample')
with np.load(p/'1.npz',allow_pickle=False) as data:scene=audit(e,data)
cmd=rows[1]['cmd']
intent=dict(kind='tcp_goal',frame='world_m',xyz=cmd['xyz'],quat=cmd['quat'])
proposal=prepare(intent,e['state'],[cmd['xyz']],scene)
paths=paths_of(json.loads((root/'b1/shadow.json').read_text())['K1-10-32'])
names=[s.m.joint(i).name for i in range(7)]
q=states[9,1:8]
with patch.object(mj,'mj_step',side_effect=AssertionError('physics prohibited')):
    for name,path in paths.items():
        a=bind(proposal,names,names,q,path,s.fk,position_tol_m=.0001,angle_tol_rad=.000625)
        assert not a['execution_authorized'] and a['collision']=='unknown'
    for bad in ('start','names','endpoint','nan','permission','mutation','reorder'):
        pp=dict(proposal);nn=names.copy();xx=paths['rrt'].copy()
        if bad=='start':xx[0,0]+=.001
        if bad=='reorder':nn.reverse()
        if bad=='names':nn[0]=nn[1]
        if bad=='endpoint':xx[-1,0]+=.1
        if bad=='nan':xx[1,0]=np.nan
        if bad=='mutation':pp['intent']=dict(pp['intent'], xyz=[0,0,0])
        if bad=='permission':pp['execution_authorized']=True
        try:bind(pp,nn,names,q,xx,s.fk,position_tol_m=.0001,angle_tol_rad=.000625)
        except ValueError:continue
        raise AssertionError(bad)
print('11 historical oracle paths bound; 7 negative controls passed; no collision authorization')

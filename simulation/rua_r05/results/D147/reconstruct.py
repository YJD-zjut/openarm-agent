import json,copy,subprocess,difflib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from harness01.context import compact,post
from r01_a11 import opening
from rua_r05.duplex import DuplexSession
from rua_r05.plan_image_view import PlanImageMixin
from rua_r05.world_delta import WorldDeltaMixin
from rua_r05.rejected_geometry import RejectedGeometry
from rua_r05.prior_depth import PriorDepth
from rua_r05.pose_axes import PoseAxes
from rua_r05.roll_options import RollOptions
policy=DuplexSession
for m in (PlanImageMixin,WorldDeltaMixin,RejectedGeometry,PriorDepth,PoseAxes,RollOptions):policy=type(m.__name__+'Session',(m,policy),{})
s=object.__new__(policy)
r=Path('runs/31383b6cee374ff9ad1e81595645698c')
events=list(map(json.loads,next(r.glob('?'*32+'.jsonl')).read_text().splitlines()))
sample=next(e for e in events if e['kind']=='sample');goal=next(e for e in events if e['kind']=='current_user_task')
with np.load(r/'1.npz',allow_pickle=False) as z:data=dict(z)
s.current=lambda:sample['state'];s.snapshot=dict(snapshot_id=sample['snapshot_id'],state_id=sample['state']['id'],eef=sample['state']['eef'],quat=sample['state']['quat'])
s.arm=SimpleNamespace(run=r,data=data);s.window46=True;s.saved={};s.variant='conditional';s.source='autonomous';s.unknown=False;s.readonly=False;s.diagnostic=None;s.seen=set();s.log=SimpleNamespace(inflight=False)
s.event=lambda *a,**kw:None;s.memory_path=Path('runs/r05-memory/S027.jsonl');s.active_task=goal['task'];s.active_task_event=goal['id'];s.dispatch_scope=s.goal_header=s.task_boundaries=s.asset_sources=s.point_sheet=True;s.motion_sheet=False
w=dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=4096,messages=opening(s,goal['task']),tools=s.model_tools)
# Intercept actual context counter without touching the body or dispatching a model.
seen=[]
def capture(w,*a,**kw):seen.append(copy.deepcopy(w));return 12000
with patch('r03g2.count',capture),patch('r04b_session.count',capture):s.prepare_context(w,0)
for i,w in enumerate(seen):
 p=Path('rua_r05/results/D147');raw=json.dumps(w).encode();(p/f'reconstructed-{i}.wire').write_bytes(raw)
 loc=json.loads(subprocess.check_output(['/usr/bin/python3','r01_v2_count.py'],input=raw))[0];srv=post('/apply-template',w)['prompt']
 diff=''.join(difflib.unified_diff(loc.splitlines(True),srv.splitlines(True),fromfile='local',tofile='service'));(p/f'reconstructed-{i}.diff').write_text(diff)
 print(i,len(loc),len(srv),loc==srv,diff[:2500])

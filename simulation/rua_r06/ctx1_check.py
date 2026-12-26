import json,numpy as np,mujoco as mj
from pathlib import Path
read=lambda p: json.loads(Path(p).read_bytes())
lines=lambda p: list(map(json.loads,Path(p).read_bytes().splitlines()))
c=lines(next(Path('data').glob('*.context.jsonl')))
out=read('result.json')
frames=lines('data/stream.jsonl')
move,=[x for x in lines('tools') if x['name']=='execute_grasp_attempt']
assert all(x['start']>move['end'] for x in lines('tools') if x['name']=='read_region_watch')
received=[]
for i in [6,13]:
 m,=[m for m in read(f'data/{i}.request.json')['messages'] if m.get('tool_call_id')==f'fix-{i-1}']
 received.extend(json.loads(m['content'])['motion_context']['rows'])
assert c==received
p=np.load('data/physics.npz'); j=read('data/layout.json')['block0']
states=dict(zip(p['time'],p['qpos']))
w=read('data/window.json')['T1'];states[w['t']]=w['qpos']
def pose(f,hand):
 T=np.eye(4); R=np.empty(9)
 a=np.r_[f['tcp_m'],np.roll(f['quat_xyzw'],1)] if hand else np.array(states[f['time_s']][j:j+7])
 mj.mju_quat2Mat(R,a[3:])
 T[:3,:3]=R.reshape(3,3);T[:3,3]=a[:3]
 return T
res=[]; during=0
for x,y in zip(c,out,strict=True):
 a=frames[x['source']['revision']-1]; b=frames[x['basis_revision']-1]
 assert a['state_id']==x['capture_state'] and b['state_id']==x['basis_state'] and b['contacts']==x['sampled_contacts']
 assert a['captured_ns']<=b['captured_ns']<=x['as_of_ns']
 inside=move['start']<a['captured_ns']<=x['as_of_ns']<move['end']
 assert inside==y['inside']
 during+=int(inside and b['time_s']>a['time_s'])
 for e,d in zip(x['estimates'],y['conditional_errors'],strict=True):
  u=np.r_[e['static_base_m'],1.]
  z,h=[(pose(b,k)@np.linalg.solve(pose(a,k),u))[:3] for k in (False,True)]
  res.append([np.linalg.norm(h-e['rigid_hand_base_m'])*1000,abs(np.linalg.norm(u[:3]-z)*1000-d['static_mm']),abs(np.linalg.norm(h-z)*1000-d['hand_mm'])])
print(len(c),during,len(res),np.max(res,axis=0))

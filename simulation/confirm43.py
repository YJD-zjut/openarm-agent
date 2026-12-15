"""Cross-check actual selected pregrasp +85mm against all 54 control commands."""
import json,sys
from pathlib import Path as P
import numpy as np
from scipy.spatial.transform import Rotation as R
for r in {r['run']:r for r in map(json.loads,open(sys.argv[1])) if r.get('endpoint',{}).get('n')==76 or r.get('endpoint',{}).get('verdict')=='inside'}.values():
 d=P('../../..')/r['path']
 read=lambda p:json.loads(p.read_text())
 if (d/'history.json').exists():
    ids=[json.loads(c['function']['arguments'])['preview_id'] for a in read(d/'history.json') for c in a.get('tool_calls',[]) if c['function']['name']=='execute_grasp_attempt']
 else:
    ids=[v['args']['preview_id'] for v in map(json.loads,(d/(d.name+'.jsonl')).read_text().splitlines()) if v['kind']=='proposal' and v['tool']=='execute_grasp_attempt']
 assert len(ids)==1
 a=read(d/'events.json')
 o=next(o for c in a['calls'] for o in c['result'].get('preview',c['result']).get('options',[]) if o['preview_id']==ids[0])
 x=np.array(o['contact_m'])+[0,0,.085];q=R.from_euler('ZX',[o['yaw_rad'],np.pi])
 if r['endpoint']['n']!=76:
    assert a['calls'][-1]['tool']=='place_on_support'
    args={c['function']['name']:json.loads(c['function']['arguments']) for v in read(d/'history.json') for c in v.get('tool_calls',[])}
    loc={c['result']['id']:c['result'] for c in a['calls'] if c['tool']=='locate_object'}
    src=loc[args['prepare_grasp_preview']['object_id']]
    dst=loc[args['place_on_support']['target_id']]
    x=np.r_[dst['center_xy_m']+(x[:2]-src['center_xy_m']),dst['high_m']+.037+.065]
 with np.load(d/r['endpoint']['file']) as z:
    h=np.vstack([z['history'],np.r_[z['eef'],z['quat']]])
 u=np.array([v['u'] for v in map(json.loads,(d/'evaluation/trace.jsonl').read_text().splitlines())][-54:])
 w=(q*R.from_quat(h[:,3:]).inv()).as_rotvec()
 delta=x-h[:,:3];mm=np.linalg.norm(delta,axis=1)*1000;rad=np.linalg.norm(w,axis=1)
 gains=[g for g in (38,16) if np.allclose(np.clip(delta[:-1]*np.where(mm[:-1,None]<35,g,38),-.53,.53),u[:,:3],atol=1e-7,rtol=0)]
 assert gains and np.max(abs(np.clip(w[:-1]*3.5,-.35,.35)-u[:,3:6]))<1e-7
 ok=(mm<3)&(rad<.045)
 assert not ok[:-1].any()
 print(json.dumps(dict(run=d.name,refs=r['refs'],id=ids[0],target=x.tolist(),near_gain=gains,mm=mm[-2:].tolist(),rad=rad[-2:].tolist(),inside=bool(ok[-1]),steps=54)))

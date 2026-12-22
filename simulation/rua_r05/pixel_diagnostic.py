"""Privileged post hoc ray check at one immutable recorded state. No policy input."""
import json
from pathlib import Path
from hashlib import sha256
import numpy as np
import mujoco as mj


def diagnose(root,packet,first,last):
    root=Path(root)
    hashes={}
    def raw(name):
        data=(root/name).read_bytes()
        hashes[name]=sha256(data).hexdigest()
        return data
    zpath=f'{packet}.npz'
    raw(zpath)
    z=np.load(root/zpath,allow_pickle=False)
    source=next(r for r in map(json.loads,raw('source.jsonl').splitlines()) if r['packet']==packet)
    step=int(z['steps'])
    if source['last_step']!=step or source['sim_time']!=float(z['time']):raise ValueError('packet binding')
    trace=list(map(json.loads,raw('evaluation/trace.jsonl').splitlines()))
    state=trace[step-1]['state']
    if state[0]!=float(z['time']):raise ValueError('time')
    raw('actual.xml')
    m=mj.MjModel.from_xml_path(str(root/'actual.xml'))
    d=mj.MjData(m);d.qpos[:]=state[1:1+m.nq];mj.mj_fwdPosition(m,d)
    queries=[]
    snapshot=None
    for n in range(first,last+1):
        w=json.loads(raw(f'{n+1}.wire'))
        c=json.loads(raw(f'{n}.response'))['choices'][0]['message'].get('tool_calls') or []
        for call in c:
            f=call['function']
            if f['name']!='surface_point':continue
            value=next(json.loads(v['content']) for v in w['messages'] if v.get('tool_call_id')==call['id'])
            if value.get('status')!='read':continue
            q=value['query']
            if q!=json.loads(f['arguments']) or value['measured_sim_s']!=float(z['time']):raise ValueError('measurement time')
            if snapshot and snapshot!=q['snapshot_id']:raise ValueError('different capture')
            snapshot=q['snapshot_id']
            K,T,depth=[z[q['camera']+suffix] for suffix in ('_K','_T','_z')]
            rays=[]
            for profile,groups in [('all',None),('visual_group1',np.array([0,1,0,0,0,0],dtype=np.uint8))]:
              for offset in (-.5,0,.5):
                  v=T[:3,:3]@np.linalg.solve(K,[q['x']+offset,q['y']+offset,1])
                  hit=np.array([-1],dtype=np.int32)
                  dist=mj.mj_ray(m,d,T[:3,3],v/np.linalg.norm(v),groups,1,-1,hit)
                  geom=int(hit[0]); body=int(m.geom_bodyid[geom]) if geom>=0 else None
                  rays.append(dict(profile=profile,offset=offset,body=body,body_name=m.body(body).name if body is not None else None,
                               geom=geom,axial_delta_mm=None if geom<0 else 1000*(dist/np.linalg.norm(v)-float(depth[q['y'],q['x']]))))
            queries.append(dict(turn=n,query=q,recorded_world_m=value['world_m'],rays=rays))
    return dict(run=root.name,packet=packet,step=step,sim_s=float(z['time']),snapshot=snapshot,
                results=queries,input_sha256=hashes,authority='privileged offline diagnostic only',
                caveat='Final qpos rays versus cached rendered depth; collision and visual geometry and subpixel differences possible. No semantic success label.')


if __name__=='__main__':
    import sys
    print(json.dumps(diagnose(sys.argv[1],*[int(x) for x in sys.argv[2:]]),indent=2))

"""After exit only. Audit the actual generated actions, feedback and pad clearance."""
from pathlib import Path
import json,sys,math,hashlib
from xml.etree import ElementTree as ET
from collections import Counter, defaultdict
import numpy as np
from rua_r07m.panda import opposed
from rua_r07b.spatial import describe

def audit(root):
    def rows(p):return list(map(json.loads,p.read_bytes().splitlines()))
    events=rows(next(root.glob('?'*32+'.jsonl')))
    assert events[-1]['kind']=='end'
    bodies=ET.parse(root/'actual.xml').find('worldbody')
    pads=[g for b in bodies.iter() if b.tag in ('body','worldbody') for g in b.findall('geom') if g.get('name','').endswith('_pad_collision')]
    assert len(pads)==2 and all(g.get('type')=='box' for g in pads)
    radii=[math.hypot(*map(float,g.get('size').split())) for g in pads]
    by=defaultdict(list)
    for x in rows(root/'evaluation/a11.jsonl'):by[x['key'][0]].append(x)
    calls={}
    received=defaultdict(list)
    tools=Counter()
    cost=[]
    for event in events:
        if event['kind']!='preflight':continue
        turn=event['turn']
        wire=(root/f'{turn}.wire').read_bytes()
        assert hashlib.sha256(wire).hexdigest()==event['wire']
        response=json.loads((root/f'{turn}.response').read_bytes())
        cost.append(response['usage']['completion_tokens'])
        for call in response['choices'][0]['message'].get('tool_calls') or []:
            f=call['function']
            assert call['id'] not in calls
            calls[call['id']]=(turn,f['name'],f['arguments'])
            tools[f['name']]+=1
        for m in json.loads(wire)['messages']:
            if m['role']=='tool' and 'pad_relation' in m['content']:
                received[m['tool_call_id']].append(turn)
    # Independently reconstruct the local surface position in the moved cuboid's
    # axes only after exit. Do not assign identity by proximity or threshold.
    from scipy.spatial.transform import Rotation
    measured=[x for group in by.values() for x in group if x['terminal']]
    result=[]
    reads=[]
    rejected=[]
    for event in events:
        if event['kind']!='receipt':continue
        r=event['result']
        cid=event['call_id']
        t,name,args=calls.get(cid,(None,None,None))
        if name=='surface_point' and 'world_m' in r:
            rel=r.get('pad_relation')
            if rel and 'pad_world_z_m' in rel:
                h=r['measured_sim_s']
                sample,=[e for e in events if e['kind']=='sample' and e['snapshot_id']==r['query']['snapshot_id']]
                assert sample['state']['id']==r['state_id']
                with np.load(root/f"{sample['source_index']}.npz") as z:
                    assert all(hashlib.sha256(z[k].tobytes()).hexdigest()==v for k,v in sample['hashes'].items())
                    assert float(z['time'])==h and describe(json.loads(str(z['hand'])),r['world_m'])==rel
            evidence=[x for x in measured if x['time']==r['measured_sim_s']]
            diagnostic=None
            if len(evidence)==1:
                box=evidence[0]['objects']['19']
                rot=Rotation.from_quat(np.roll(box['quat'],-1)).as_matrix()
                half=np.array([.039,.0245,.026])
                point=rot.T@(np.array(r['world_m'])-box['xyz'])
                diagnostic=dict(top_z_m=2*box['xyz'][2]-box['clearance'],local_m=point.tolist(),
                    abs_minus_half_m=(abs(point)-half).tolist(),table_link=1 in box['links'])
            reads.append(dict(turn=t,query=r['query'],world=r['world_m'],relation=rel,full_return_in=received[cid],
                              offline_only=diagnostic))
        if r['status']=='not_started':
            rejected.append([t,name,r.get('reason') or r.get('output',{}).get('error')])
        if not r.get('execution'):continue
        xs=by[r['execution']]
        entry=dict(turn=t,tool=name,arguments=args,status=r['status'],step=r.get('body',{}).get('steps'),
                   action=xs[0]['action'] if xs else None)
        if xs:
            entry.update(tcp_m=xs[-1]['tcp'],opposed=sum(map(opposed,xs)),rows=len(xs))
            if xs[0]['action']=='close':
                entry['pad_bound_min_above_box_mm']=min(1000*(min(p[2]-rad for p,rad in zip(x['pads'],radii))-
                    (2*x['objects']['19']['xyz'][2]-x['objects']['19']['clearance'])) for x in xs)
        result.append(entry)
    return dict(tools=tools,generated=cost,reads=reads,executions=result,rejected=rejected)

if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))

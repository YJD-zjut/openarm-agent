"""S005/T motion archive cross-check. No policy, reference, scorer or integration."""
from pathlib import Path
import os
import sys
import json
import math
import hashlib
import xml.etree.ElementTree as ET
from collections import Counter,defaultdict
from itertools import groupby

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from r01_shadow import Static
from .quarantine import proof

OUT=Path(os.environ['R04_OUTPUT'])
sha=lambda b:hashlib.sha256(b).hexdigest()


def only(seq):
    x,=seq
    return x


def source(folder):
    root=folder/'read'
    run=only(x for x in root.iterdir() if len(x.name)==32)
    expected={e:s for s,e in (l.split(maxsplit=1) for l in (folder/'originals.sha256').read_text().splitlines())}
    for f in root.rglob('*'):
        if f.is_file():
            assert sha(f.read_bytes())==expected[str(f.relative_to(root))]
    ev=defaultdict(list)
    history=[]
    f=only(run.glob('*.jsonl'))
    for i,row in enumerate(map(json.loads,f.open()),1):
        assert row['id']==f.stem+'/'+str(i)
        ev[row['kind']].append(row)
        history.append(row)
    assert history[-1]['kind']=='end' and not history[-1]['unknown'] and not history[-1]['locked']
    return run,expected,ev,history


def skeleton(xml):
    # Foreign mesh paths are not remapped to unrelated assets. Take only
    # the numeric joints, links, real inertias and grip site needed for FK.
    original=ET.parse(xml)
    root=ET.Element('mujoco')
    ET.SubElement(root,'compiler',angle='radian',autolimits='true')
    world=ET.SubElement(root,'worldbody')
    arm=original.find('.//body[@name="robot0_base"]')
    for b in list(arm.iter('body')):
        for child in list(b):
            if child.tag in ('body','joint','inertial'):
                continue
            if child.tag=='site' and child.get('name')=='gripper0_grip_site':
                continue
            b.remove(child)
    world.append(arm)
    path=OUT/'kinematic.xml'
    ET.ElementTree(root).write(path)
    x=Static(path)
    assert x.m.nq==9 and x.m.ngeom==0
    return x


def err(body,q,cmd):
    x,r=body.fk(q)
    return [1000*math.dist(x,cmd['xyz']),float((r.inv()*Rotation.from_quat(cmd['quat'])).magnitude())]


def raw(run,ev,history):
    ops=list(map(json.loads,(run/'control/audit.jsonl').open()))
    entries=(run/'evaluation/trace.jsonl').read_bytes().splitlines(keepends=True)
    trace=list(map(json.loads,entries))
    assert [a['step'] for a in trace]==list(range(1,len(trace)+1))
    q=np.array([x['state'][1:8] for x in trace])
    keys=[o['receipt']['execution'] for o in ops[1:]]
    assert len(set(keys))==len(keys) and len(keys)==len(ev['authorized'])
    index={v['id']:v for v in history}
    assert [e['execution'] for e in ev['dispatch']]==[e['execution'] for e in ev['boundary']]==keys
    record=(run/'evaluation/a11.jsonl').open()
    prefix=hashlib.sha256()
    count=0
    terminal=[]
    facts=[]
    projection=[]
    for i,o in enumerate(ops):
        a=o['receipt']
        k=a['execution']
        assert o['start']==count and o['end']==count+a['steps']
        assert not (o['errors'] or o['late'] or a['first'])
        assert a['status']=='segment_finished' and o['revision']=='panda-bound-2'
        assert o['width']==25 and len(o['samples'])-1==o['scans']==25*a['steps']
        if i:
            request=ev['dispatch'][i-1]
            assert request['cmd']==o['cmd'] and ev['boundary'][i-1]['proof']==proof(o)
            decision=index[k]['decision']
            auth=only(p for p in ev['authorized'] if p['decision']==decision)
            assert auth['wall_ns']<=request['wall_ns'] and auth['before']['id']==index[decision]['intent']['state_id']
            assert auth['before']['steps']==o['start'] and not auth['before']['locked']
        for j,pkt in enumerate(o['samples']):
            row=json.loads(next(record))
            last=j==o['scans']
            assert row['key']==[k,o['revision']]
            expect=[a['steps'],26] if last else [1+j//25,1+j%25]
            assert row['index']==pkt[:2]==expect and row['terminal']==last
            assert abs(row['time']-(count*.05+j*.002))<1e-8 and pkt[2:]==[row['time'],row['fingers']]
            if i<=9:
                prefix.update(json.dumps({x:v for x,v in row.items() if x!='key'},sort_keys=True).encode())
            if last:
                terminal.append(row['tcp'])
                continue
            bodies=[]
            for obj in (19,21):
                item=row['objects'][str(obj)]
                sides=set(int(b>=16) for b,kb,ok in row['fingers'] if kb==obj and ok and 14<=b<=17)
                table=any(set(x[2:4])=={1,obj} for x in row['pairs'])
                bodies.append([*item['xyz'],item['clearance'],len(sides),table])
            facts.append(bodies)
        projection.append(dict(id=k,start=o['start'],end=o['end'],error=o['error'],cmd=o['cmd']))
        count+=a['steps']
    assert next(record,None) is None and count==len(trace)
    assert [o['end'] for o in ops][9]==263
    return dict(run=run.name,exposures=len(terminal),dispatches=len(keys),steps=count,scans=len(facts),
             xml_sha=sha((run/'actual.xml').read_bytes()),trace_prefix=sha(b''.join(entries[:263])),
             solver_prefix_except_id=prefix.hexdigest(),prefix_errors=[p['error'] for p in projection[:10]],
             total_errors=dict(Counter(p['error'] for p in projection[1:]))),projection,q,np.array(facts),terminal


def effect(samples):
    positions=samples[:,:3]
    on_table=samples[:,5].astype(bool)
    sides=samples[:,4]
    free=(sides==2)&~on_table
    supported=(sides==0)&on_table
    n=len(supported)
    while n and supported[n-1]:
        n-=1
    return dict(delta_mm=(1000*(positions[-1]-positions[0])).tolist(),
                peak_mm=float(np.linalg.norm(positions-positions[0],axis=1).max()*1000),
                peak_clearance_mm=float(samples[:,3].max()*1000),
                any_finger_samples=int((sides>0).sum()),opposed_off_support_samples=int(free.sum()),
                longest_opposed_off_support_s=.002*max((sum(g) for k,g in groupby(free) if k),default=0),
                no_finger_table_tail_s=(len(samples)-n)*.002)


def charges(run,expected,ev,history):
    pairs=ev['preflight']
    charge=ev['charge']
    got=ev['delivery']
    assert len(pairs)==len(charge)+1==len(got)+1 and len(got)==638
    checked={}
    total=0
    for n,p in enumerate(pairs,1):
        assert p['turn']==n and p['spent']==total
        index=run.name+'/'+str(n)
        assert expected[index+'.wire']==p['wire']
        assert p['expected']==sum(x[-1] for x in p['segments'])+143*p['images']
        if n==len(pairs):
            assert index+'.response' not in expected and history[-2]==p
            break
        c,d=charge[n-1],got[n-1]
        assert c['turn']==n and c['status']==200 and d['wire']==p['wire'] and d['accepted_response']
        assert p['wall_ns']<=d['wall_ns']<=c['wall_ns']
        assert index+'.response' in expected
        path=run/(str(n)+'.response')
        if path.exists():
            reply=json.loads(path.read_bytes())
            u=reply['usage']
            assert u['total_tokens']==c['spent']-total
            assert u['prompt_tokens']==p['expected']
            assert u['completion_tokens']+u['prompt_tokens']==u['total_tokens']
            calls=reply['choices'][0]['message'].get('tool_calls') or []
            checked[n]=dict(used=u,flat=p['flat'],calls=[r['function']['name'] for r in calls])
        total=c['spent']
    stop=json.loads(only(run.parent.rglob('research-stop.json')).read_bytes())
    assert stop['last']==history[-2]['id'] and stop['turn']==len(pairs)
    return dict(charged=total,verified_usage_sample=checked,known=len(charge),
                first_window=charge[31]['spent'],censored_request=stop['turn'],
                researcher_censor=stop['reason'],last_usage=None)


def review(root):
    audit={}
    cases=[]
    for tag in ('R08S005','R08T001A','R08T002'):
        run,expected,ev,history=source(root/tag)
        measures,ops,q,bodies,terminal=raw(run,ev,history)
        cases.append((ops,q,terminal))
        audit[tag]=measures
        if tag=='R08S005':
            costs=charges(run,expected,ev,history)
            body=skeleton(run/'actual.xml')
            body.reset(np.r_[q[9],.02,-.02])
            plans=ev['workspace_plan']
            trigger=plans[10]
            assert trigger['record']['ref']=='p11'
            call=lambda n:json.loads((run/(str(n)+'.response')).read_bytes())['choices'][0]['message']['tool_calls'][0]['function']
            assert call(37)['name']=='preview_move' and json.loads(call(37)['arguments'])==trigger['record']['args']
            assert call(38)['name']=='execute_plan' and json.loads(call(38)['arguments'])==dict(ref='p11')
            assert 'p11' in (run/'38.wire').read_text()
            cmd=ops[10]['cmd']
            assert trigger['record']['prediction']['target']==cmd and np.array_equal(q[262],trigger['joints'][0])
        measures['effect']=[{str(n):effect(bodies[a:b,i]) for i,n in enumerate((19,21))}
                           for a,b in ((250,263*25),(263*25,len(bodies)))]
        measures['fk_vs_terminal_mm']=[float(math.dist(body.fk(q[t['end']-1])[0],x)*1000)
                                       for t,x in zip(ops,terminal,strict=True)]
        print(tag,len(q),len(bodies),measures['trace_prefix'][:8],max(measures['fk_vs_terminal_mm']),flush=True)
    assert all(len({r[k] for r in audit.values()})==1 for k in ('xml_sha','trace_prefix','solver_prefix_except_id'))
    start=cases[0][1][262]
    goal=np.array(cmd['xyz']),Rotation.from_quat(cmd['quat'])
    endpoint,ee,aa=body.ik(cases[0][1][9],goal)
    initial,orientation=body.fk(start)
    cases_data={}
    for (tag,meta),(ops,q,_) in zip(audit.items(),cases,strict=True):
        assert np.array_equal(q[:263],cases[0][1][:263]) and ops[10]['start']==263
        steps=[]
        for i,o in enumerate(ops[10:] if tag!='R08S005' else ops[10:11],1):
            actual=q[o['end']-1]
            seg=dict(start=o['start'],end=o['end'],terminal=o['error'],target=o['cmd'],
                     joint4=float(actual[3]),actual_q=actual.tolist(),fk_error_mm_rad=err(body,actual,o['cmd']),
                     parent_error_mm_rad=err(body,actual,cmd),
                     joint4_above_nominal=int((q[o['start']:o['end'],3]>body.hi[3]).sum()))
            if tag=='R08T002':
                ref=start+(endpoint-start)*i/5
                seg.update(reference_q=ref.tolist(),fk_versus_waypoint=err(body,ref,o['cmd']),
                           branch_rad=float(np.max(np.abs(ref-actual))))
            steps.append(seg)
        cases_data[tag]=steps
    return dict(costs=costs,audit=audit,branches=cases_data,ik_from_first=dict(endpoint=endpoint.tolist(),
                     residual=[ee,aa]),scope='Reduced kinematic model only; no collision or control replication.')


if __name__=='__main__':
    res=review(Path(sys.argv[1]))
    (OUT/'review.json').write_text(json.dumps(res,allow_nan=False,indent=2))
    print('completed',res['costs']['charged'],flush=True)

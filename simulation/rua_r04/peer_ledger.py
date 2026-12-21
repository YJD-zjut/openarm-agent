"""Independent post-run reader for Panda R04. Does not import a simulator or policy."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import os
import re
import sys

import numpy as np
from scipy.spatial.transform import Rotation


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lines(data):
    return list(map(json.loads,data.splitlines()))


def one(events,kind,**attrs):
    result,=[e for e in events if e['kind']==kind and all(e[k]==v for k,v in attrs.items())]
    return result


def wire_audit(d,events,files):
    deliveries=[e for e in events if e['kind']=='delivery']
    assert len(deliveries)==len(list(d.glob('*.response')))==len(list(d.glob('*.wire.refs')))
    spent=0
    all_calls={}
    summaries=[]
    for i,e in enumerate(deliveries,1):
        wire=re.sub(rb'@R02PNG([a-f0-9]{64})@',
                    lambda m:(d.parent/(m[1].decode()+'.b64')).read_bytes(),
                    (d/f'{i}.wire.refs').read_bytes())
        raw=(d/f'{i}.response').read_bytes()
        assert sha(wire)==files[f'{i}.wire']==e['wire'] and e['accepted_response']
        assert sha(raw)==files[f'{i}.response']
        request=json.loads(wire)
        reply=json.loads(raw)
        assert request['model']==reply['model']
        u=reply['usage']
        assert u['total_tokens']==u['prompt_tokens']+u['completion_tokens']
        spent+=u['total_tokens']
        bill=one(events,'charge',turn=i)
        assert bill['spent']==spent and bill['status']==200
        calls=reply['choices'][0]['message'].get('tool_calls') or []
        for c in calls:
            assert c['id'] not in all_calls
            f=c['function']
            all_calls[c['id']]=(f['name'],json.loads(f['arguments']))
        summaries.append(dict(turn=i,wire=e['wire'],response=sha(raw),calls=[
            c['function']['name'] for c in calls],tokens=u['total_tokens']))
    return all_calls,summaries,spent


def contact_info(r,target):
    other={14:0,15:0,16:1,17:1}
    obj=r['objects'][target]
    points=[]
    for a,b,i,j,g,p,n,_ in r['pairs']:
        if not ({i,j}&{12,14,15,16,17}):continue
        # Object quaternion in a11 is MuJoCo xquat wxyz.
        local=None
        if int(target) in (i,j):
            rot=Rotation.from_quat(np.roll(obj['quat'],-1))
            local=(rot.inv().apply(np.subtract(p,obj['xyz']))*1000).tolist()
        points.append(dict(geoms=[a,b],bodies=[i,j],target_in_pair=int(target) in (i,j),
                           gap_mm=g*1000,world_mm=np.multiply(p,1000).tolist(),
                           local_mm=local,pair_normal=n))
    return dict(index=r['index'],t=r['time'],fingers=r['fingers'],points=points,
                error=r['error'],table_gap_mm=1000*obj['clearance'])


def read_trial(data,tag):
    d=data/tag
    files=json.loads((d/'files.json').read_bytes())
    raw,=d.glob('?'*32+'.jsonl')
    for f in (raw,d/'control/audit.jsonl',d/'source.jsonl'):
        assert sha(f.read_bytes())==files[str(f.relative_to(d))],f
    events=lines(raw.read_bytes())
    assert len({e['id'] for e in events})==len(events)
    ids={e['id']:i for i,e in enumerate(events)}
    calls,requests,tokens=wire_audit(d,events,files)
    bykind=lambda k:[e for e in events if e['kind']==k]
    boundary=gzip.decompress((d/'boundary.jsonl.gz').read_bytes())
    assert boundary==(d/'control/audit.jsonl').read_bytes()
    commands=lines(boundary)
    scans=lines(gzip.decompress((d/'a11.jsonl.gz').read_bytes()))
    loads=lines(gzip.decompress((d/'evaluation/loads.jsonl.gz').read_bytes()))
    trace=lines((d/'evaluation/trace.jsonl').read_bytes())
    assert len(bykind('execution'))==len(bykind('authorized'))==len(bykind('dispatch'))==len(commands)-1
    assert len(bykind('experience'))==len(commands)-1
    t=0
    offset=0
    segments=[]
    terminals=[]
    for ix,c in enumerate(commands):
        rx=c['receipt']
        n=rx['steps']
        start=c['start']
        assert start==t and c['end']==t+n and n*25==c['scans']
        sub=scans[offset:offset+25*n+1]
        assert len(sub)==len(c['samples'])==n*25+1
        for k,(r,sample) in enumerate(zip(sub,c['samples'])):
            final=k==25*n
            expected=[n,26] if final else [k//25+1,k%25+1]
            assert r['index']==expected==sample[:2] and r['terminal']==final
            assert r['time']==sample[2] and abs(r['time']-(25*t+k)*.002)<1e-8
            assert r['key']==[rx['execution'],c['revision']]
            assert r['fingers']==sample[3]
        terminals.append(sub[-1])
        offset+=len(sub)
        t+=n
        if not ix:
            assert rx['execution']=='init'
            continue
        key=rx['execution']
        x=one(events,'execution',id=key)
        decision=one(events,'decision',id=x['decision'])
        auth=one(events,'authorized',decision=x['decision'])
        intent=decision['intent']
        disp=one(events,'dispatch',execution=key)
        exp=one(events,'experience',execution=key)
        assert ids[decision['id']]<ids[auth['id']]<ids[key]<ids[disp['id']]<ids[exp['id']]
        assert x['expected_op']==ix-1 and disp['cmd']==c['cmd'] and not auth['before']['locked']
        assert auth['before']['steps']==start
        assert exp['decision']==x['decision'] and exp['admission']=='unreviewed'
        cmd=c['cmd']
        target=auth['target']
        for k,v in cmd.items():
            if k=='hold_steps':
                assert intent['name']=='maintain_pose' and intent['args']['steps']==v
                assert target['reference']=='current_state' and target['xyz']==auth['before']['eef']
            else:assert target[k]==v,(tag,k)
        if 'state_id' in target:assert target['state_id']==auth['before']['id']
        result=one(events,'receipt',call_id=intent['call_id'])['result']
        assert result['execution']==key and result['status']==exp['status']
        if rx['status'] in ('segment_finished','interrupted'):
            if rx['status']=='interrupted':
                assert ix==len(commands)-1 and one(events,'end')['locked']
            effect=one(events,'effect',execution=key)
            assert effect['result']['revision']==c['revision'] and effect['result']['steps']==t
            assert ids[disp['id']]<ids[effect['id']]<ids[exp['id']]
        else:
            assert rx['status']==result['status']=='unknown' and ix==len(commands)-1
            assert not any(e['execution']==key for e in bykind('effect'))
            one(events,'unverified_ack',execution=key)
            assert one(events,'end')['unknown'] and one(events,'end')['locked']
            assert not any(e['kind']=='dispatch' for e in events[ids[exp['id']]:])
        if requests:
            logged=one(events,'g2_intent',cid=intent['call_id'])
            original=logged['tool'],logged['args']
            cursor=intent['call_id']
            ancestors=set()
            while cursor not in calls:
                assert cursor not in ancestors
                ancestors.add(cursor)
                component=one(events,'component',child=cursor)
                child=one(events,'g2_intent',cid=cursor)
                assert (component['tool'],component['args'])==(child['tool'],child['args'])
                parent=one(events,'decision',id=component['parent'])
                assert ids[parent['id']]<ids[component['id']]<ids[child['id']]
                assert parent['intent']['name'] in ('workspace','follow_plan')
                cursor=parent['intent']['call_id']
            top=one(events,'g2_intent',cid=cursor)
            assert calls[cursor]==(top['tool'],top['args'])
            if cursor==intent['call_id']:assert calls[cursor]==original
            if original[0]=='execute_plan':
                plans=[e['result'] for e in events[:ids[decision['id']]] if e['kind']=='receipt'
                       and e['result'].get('ref')==original[1]['ref']]
                assert plans and all({k:v for k,v in p.items() if k!='fresh'}==
                                     {k:v for k,v in plans[-1].items() if k!='fresh'} for p in plans)
                assert all(type(p.get('fresh',False)) is bool for p in plans)
                plan=plans[-1]
                assert intent['name']=='move' and intent['args']==plan['args']
                assert plan['state']==auth['before']['id']
                assert all(target[k]==v for k,v in plan['prediction']['target'].items())
            else:
                assert original==(intent['name'],intent['args'])
        delta=None
        if 'xyz' in cmd:
            delta=(1000*np.subtract(sub[-1]['tcp'],cmd['xyz'])).tolist()
        entry=dict(op=ix,origin=decision['source'],tool=intent['name'],cmd=cmd,
                   id=key,steps=n,receipt=rx['status'],status=result['status'],residual_mm=delta,
                   first=rx.get('first'),first_error=None,terminal_error=sub[-1]['error'])
        entry.update(error=c['error'],input_gap=auth['before']['gap_m'],
                     body_gap=(result.get('body') or {}).get('gap_m'),
                     physical_sim_range_s=[sub[0]['time'],sub[-1]['time']])
        errors=[r for r in sub if r['error']]
        if errors:
            assert errors[0]['index']==rx['first']['sample']
            force=[]
            for row in loads[start*25:t*25]:
                if row['solve_s']<errors[0]['time']:continue
                f=[c['force_N'] for c in row['contacts'] if c['role']=='hand' and c['force_N'] is not None]
                if f:force.append(np.sum(f,axis=0))
            entry.update(first_error=contact_info(errors[0],'19'),last=contact_info(sub[-1],'19'),
                         first_force_on_body_N=force[0].tolist() if force else None,
                         peak_net_hand_N=float(max(map(np.linalg.norm,force),default=0)),
                         force_scope='target body19 only; may not be actual first-contact partner',
                         impulse_from_hand_Ns=(np.sum(force,axis=0)*.002).tolist() if force else None,
                         error_count=len(errors),remaining_intervals=round((sub[-1]['time']-errors[0]['time'])/.002))
        if requests:
            memo,=[e['record'] for e in bykind('memory_write') if e['record']['execution']==key]
            entry.update(memo_physical=memo.get('physical_feedback') is not None,
                         receipt_physical=result.get('physical_feedback') is not None)
        segments.append(entry)
    assert offset==len(scans) and [r['step'] for r in trace]==list(range(1,t+1))
    assert len(loads)==25*t
    for k,r in enumerate(loads):
        assert r['target']=='19' and abs(k*.002-r['solve_s'])<1e-8 and abs(r['post_s']-r['solve_s']-.002)<1e-9
    compositions=[]
    for receipt in bykind('receipt'):
        r=receipt['result']
        if 'components' not in r:continue
        children=[c for c in r['components'] if c.get('execution')]
        for c in children:
            dispatch=one(events,'dispatch',execution=c['execution'])
            child=one(events,'receipt',call_id=c['call_id'])['result']
            assert child['execution']==c['execution'] and child['status']==c['status']
            assert ids[dispatch['id']]<ids[receipt['id']]
        if r.get('executed_components') is not None:
            assert r['executed_components']==children
        if children and r.get('output',{}).get('error'):
            assert r['status'] in ('partial','unknown','interrupted')
        if children:
            compositions.append(dict(call_id=receipt['call_id'],status=r['status'],components=r['components'],
                               executed=r.get('executed_components'),error=r.get('output',{}).get('error')))
    # Removing terminal duplicates does not let a frame before an invalid sample extend the interval.
    ref=terminals[0]['objects']['19']
    base=ref['xyz'][2]
    tol=abs(ref['clearance'])
    def qualifies(r):
        o=r['objects']['19']
        return (not r['error'] and not o['links'] and o['clearance']>tol and o['xyz'][2]>base+.03 and
                {finger//2 for finger,obj,ok in r['fingers'] if obj==19 and ok and finger in (14,15,16,17)}=={7,8})
    start=scans[-1]['time']
    for r in reversed(scans):
        if not qualifies(r):break
        start=r['time']
    end=scans[-1]['objects']['19']
    interval=[r for r in loads if r['solve_s']>=start-1e-9]
    def vertical(r,role):
        return sum(c['force_N'][2] for c in r['contacts'] if c['role']==role and c['force_N'] is not None)
    bad=[e for e in bykind('receipt') if e['result'].get('status')=='not_started']
    rejected=[(e['call_id'],e['result'].get('reason') or e['result'].get('output',{}).get('error')) for e in bad]
    report=dict(tag=tag,requests=requests,tokens=tokens,compositions=compositions,steps=t,samples=len(scans),segments=segments,
                admission=sorted(set(e['admission'] for e in bykind('experience'))),locked=one(events,'end')['locked'],
                terminal_height_change_mm=1000*(end['xyz'][2]-base),terminal_gap_mm=1000*end['clearance'],
                opposition_free_30mm_s=scans[-1]['time']-start,load_samples=len(interval),
                independent_support=sum(vertical(r,'hand')>0 and not any(vertical(r,k) for k in ('other','table')) for r in interval),
                stored_reads=len(bykind('memory_read')),archive_reads=len(bykind('archive_request')),
                rejection_counts=dict(Counter(str(v) for _,v in rejected)),
                invalid_inputs=[calls[key] for key,reason in rejected if reason=='invalid_contract'],
                answer=[e['text'] for e in bykind('answer')])
    if tag=='R04S41':
        delegated=[e for e in bykind('g2_intent') if e['parent']=='follow']
        report['delegated_tools']=[x['tool'] for x in delegated]
        report['follow_receipts']=[r['result'].get('status') for r in bykind('receipt')
                                    if any(r['call_id']==e['intent']['call_id'] and e['intent']['name']=='follow_plan'
                                           for e in bykind('decision'))]
    report['peak_dz_mm']=1000*(max(r['objects']['19']['xyz'][2] for r in scans if r['time']>=terminals[0]['time'])-base)
    return report


if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable assertions')
    root=Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-sources'/sys.argv[1]/'r03c_data'
    for tag in sys.argv[2:]:
        r=read_trial(root,tag)
        (Path(os.environ['R04_OUTPUT'])/(tag+'.json')).write_text(json.dumps(r,indent=2,allow_nan=False))
        print(tag,len(r['requests']),r['tokens'],r['steps'],r['samples'],r['locked'],
              round(r['terminal_height_change_mm'],4),round(r['terminal_gap_mm'],4),
              round(r['opposition_free_30mm_s'],5),r['independent_support'],r['load_samples'],r['rejection_counts'])

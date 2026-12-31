"""Independent event/physics review of paired Panda trials, without resimulating them."""
from collections import Counter
import io
import json
import math
import os
from pathlib import Path
import sys
import tarfile
import numpy as np
from scipy.spatial.transform import Rotation
from rua_r07bm.cross import ledger,rows
from rua_r07m.panda import sha,one,opposed,cost
from .quarantine import proof


def flat(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,separators=(',',':')).encode()


def evidence(ev,events,ops,data):
    step=0
    offset=0
    index={e['id']:e for e in events}
    dispatch={e['execution']:e for e in ev['dispatch']}
    verified={e['execution']:e['proof'] for e in ev['boundary']}
    unknown={e['execution']:e for e in ev['unverified_ack']}
    assert len(dispatch)==len(ops)-1==len(ev['execution'])==len(ev['authorized'])
    assert list(dispatch)==[a['receipt']['execution']for a in ops[1:]]
    assert not set(verified)&set(unknown) and set(dispatch)==set(verified)|set(unknown)
    assert len(unknown)==int(events[-1]['unknown'])
    steps=[]
    for j,op in enumerate(ops):
        r=op['receipt']
        k=r['execution']
        assert step==op['start'] and op['end']==step+r['steps'] and not op['late']
        assert op['width']==25 and op['scans']==25*r['steps']==len(op['samples'])-1
        record=dict(action=op['action'],execution=k,first=step,last=op['end'],cmd=op['cmd'],
                    disposition=r['status'],err=op['error'],first_report=r['first'],stop_confirmed=r['stop_confirmed'])
        if j:
            decision=index[index[k]['decision']]
            a=one(v for v in ev['authorized'] if v['decision']==decision['id'])
            assert a['wall_ns']<=dispatch[k]['wall_ns'] and dispatch[k]['cmd']==op['cmd']
            assert a['before']['steps']==op['start'] and not a['before']['locked']
            assert a['before']['id']==decision['intent']['state_id']
            record.update(source=decision['source'],call=decision['intent'].get('call_id'),intent=decision['intent']['name'])
            if k in verified:
                assert verified[k]==proof(op)
            else:
                assert op is ops[-1] and r['status']=='unknown'
                assert sha(repr(proof(op)).encode())==unknown[k]['received_digest']
                assert not r['stop_confirmed'] and events[-1]['locked']
        if op['errors']:
            assert r['first']['sample']==op['errors'][0][0]
        group=data[offset:offset+op['scans']+1]
        for i,(packet,sample) in enumerate(zip(op['samples'],group,strict=True)):
            stop=i==op['scans']
            expected=[r['steps'],26] if stop else [1+i//25,1+i%25]
            assert sample['key']==[k,op['revision']] and sample['terminal']==stop
            assert packet[:2]==sample['index']==expected and abs(sample['time']-step*.05-i*.002)<1.e-8
            assert packet[2:]==[sample['time'],sample['fingers']]
        record.update(scans=op['scans'],observed_errors=op['errors'])
        steps.append(record)
        step=op['end']
        offset+=len(group)
    assert offset==len(data)
    return steps


def live_cost(raw,ev,ops,steps):
    totals=Counter()
    after=[]
    proposals={}
    receipts={}
    turns=[]
    pre,delivered,charged=(ev[k]for k in ('preflight','delivery','charge'))
    assert len(delivered)==len(charged)
    assert len(delivered)<=len(pre)<=len(delivered)+1
    assert len(ev['research_followup'])==1
    answer=one(ev['answer'])
    boundary=one(ev['research_followup'])
    for t,p in enumerate(pre,1):
        wire=raw[f'{t}.wire']
        w=json.loads(wire)
        assert sha(wire)==p['wire'] and p['turn']==t
        assert p['spent']==totals['tokens']
        if t>len(delivered):
            assert f'{t}.response' not in raw
            continue
        d,c=delivered[t-1],charged[t-1]
        assert d['wire']==p['wire'] and d['accepted_response'] and c['status']==200
        assert p['wall_ns']<=d['wall_ns']<=c['wall_ns']
        r=json.loads(raw[f'{t}.response'])
        totals.update(cost(w,r,p['expected'],'low'))
        assert c['spent']==totals['tokens']
        msg=one(r['choices'])['message']
        actions=[]
        for call in msg.get('tool_calls') or []:
            cid=call['id']
            f=call['function']
            assert cid not in proposals
            proposals[cid]=dict(turn=t,tool=f['name'],args=json.loads(f['arguments']),accept=d['wall_ns'])
            actions.append(f['name'])
        for m in w['messages']:
            if m.get('role')=='tool':
                receipts.setdefault(m['tool_call_id'],(t,m['content']))
        if p['wall_ns']>boundary['wall_ns']:
            after.append(dict(turn=t,tools=actions,usage=r['usage']['total_tokens']))
        if msg.get('content')==answer['text']:
            turns.append(t)
    for entry,dis in zip(steps[1:],ev['dispatch'],strict=True):
        cid=entry['call']
        rec=proposals[cid]
        assert rec['accept']<=dis['wall_ns']
        entry.update(model=rec)
        if cid in receipts:
            t,blob=receipts[cid]
            entry['first_receipt']=dict(first_turn=t,sha=sha(blob.encode()),includes_execution=entry['execution']in blob)
            if entry['disposition']=='unknown':
                entry['first_receipt']['feedback']=json.loads(blob)
    assert max(x['wall_ns'] for x in ev['dispatch'])<boundary['wall_ns']
    return dict(usage=totals,preflights=len(pre),answer_turn=one(turns),answer=answer['text'],followup=boundary,
                later=after,later_token_sum=sum(a['usage']for a in after),unanswered=len(pre)-len(delivered),
                release_proposal=steps[-1]['model'],last_receipt=steps[-1].get('first_receipt'))


def sample(x):
    obj=x['objects']['19']
    R=Rotation.from_quat(np.roll(obj['quat'],-1)).as_matrix()
    clearance=obj['xyz'][2]-np.abs(R[2])@[.039,.0245,.026]
    assert abs(clearance-obj['clearance'])<1.e-8
    body=[p for p in x['pairs']if 19 in p[2:4]]
    contacts=[p for p in body if 1 in p[2:4]]
    pads=sorted({b for p in body for b in p[2:4] if b in (14,15,16,17)})
    assert len(contacts)==obj['links'].count(1)
    return dict(t=x['time'],index=x['index'],terminal=x['terminal'],action=x['action'],xyz=obj['xyz'],
                clearance_mm=clearance*1000,tcp=x['tcp'],fingers=pads,opposed=opposed(x),
                table=len(contacts),other=sorted(set(obj['links'])-{1,14,15,16,17}),
                gaps_mm=[p[4]*1000 for p in contacts],error=x.get('error'))


def describe(data):
    poses=[sample(r)for r in data]
    release=[p for p in poses if p['action']=='release']
    starts=[]
    if release:
        last=None
        for i,v in enumerate(release):
            status=(bool(v['table']),v['fingers'],v['error'],v['terminal'])
            if status!=last:
                starts.append(v)
                last=status
        free=[x for x in release if not x['table'] and not x['terminal']]
    tail=[]
    for x in poses[::-1]:
        if x['other'] or x['fingers'] or not x['table']:
            break
        tail.append(x)
    grasp=[x for x in poses if not x['table'] and x['opposed'] and not x['other']]
    start,end=poses[0],poses[-1]
    return dict(start=start,end=end,net_mm=(1000*(np.array(end['xyz'])-start['xyz'])).tolist(),
         net_xy_mm=math.dist(end['xyz'][:2],start['xyz'][:2])*1000,
         highest_opposed_clear_mm=max((x['clearance_mm']for x in grasp),default=None),
         neighbor_max_mm=1000*max(math.dist(x['objects']['21']['xyz'],data[0]['objects']['21']['xyz'])for x in data),
         table_only_tail_s=tail[0]['t']-tail[-1]['t'] if tail else None,
         table_drift_mm=1000*max((math.dist(p['xyz'],end['xyz'])for p in tail),default=0) if tail else None,
         hand_motion_tail_mm=1000*math.dist(tail[0]['tcp'],tail[-1]['tcp'])if tail else None,
         release_changes=starts,release_steps_scanned=len(release)-int(bool(release)),
         release_peak_clear_mm=max((p['clearance_mm']for p in release),default=None),
         release_no_table_observed_s=len(free)*.002 if release else None,
         release_no_finger_no_table_s=sum(not x['fingers']for x in free)*.002 if release else None,
         release_first_no_table=free[0] if release and free else None,
         release_last_no_table=free[-1] if release and free else None)


def main(root):
    out=Path(os.environ['R04_OUTPUT'])
    with tarfile.open(root/'R08S011'/'traces.tar.xz')as tf:
        members=tf.getmembers()
        traces={v.name:tf.extractfile(v).read() for v in members if v.isfile()}
    assert len(traces)==len(members)==3
    result={}
    used=set()
    for tag in ('R08S011','R08T005','R08T006'):
        folder=root/tag
        name,raw,manifest,reg,ev,history=ledger(tag,folder)
        expected={n:h for h,n in (l.split(maxsplit=1)for l in (folder/'originals.sha256').read_text().splitlines())}
        member=name+'/evaluation/trace.jsonl'
        assert sha(traces[member])==expected[member]
        used.add(member)
        source=traces[member].splitlines(keepends=True)
        ops=rows(raw['control/audit.jsonl'])
        phys=rows(raw['evaluation/a11.jsonl'])
        steps=evidence(ev,history,ops,phys)
        assert ops[-1]['end']==len(source)
        r_idx=one(o['start'] for o in ops if o['action']=='release')
        assert r_idx==142
        assert [x['step']for x in rows(traces[member])]==list(range(1,len(source)+1))
        common=[{k:v for k,v in x.items()if k!='key'}for x in phys]
        idx=next(i for i,x in enumerate(phys) if x['action']=='release')
        payload=describe(phys[ops[0]['scans']:])
        info=dict(run=name,code=reg['code'],source=reg['source'],unknown=history[-1]['unknown'],
                  locked=history[-1]['locked'],xml=sha(raw['actual.xml']),
                  trace_hash=sha(traces[member]),before_release=sha(b''.join(source[:r_idx])),
                  scan_prefix=sha(flat(common[:idx])),all_scans_without_identity=sha(flat(common)),
                  n_integrator=sum(x['scans']for x in ops),operations=steps,physical=payload,
                  selector=one(x['cmd'] for x in steps if x['action']=='release'))
        if tag=='R08S011':
            info['policy']=live_cost(raw,ev,ops,steps)
        print(tag,info['before_release'][:12],info['scan_prefix'][:12],info['all_scans_without_identity'][:12],
              info['trace_hash'][:12],flush=True)
        result[tag]=info
        (out/(tag+'.json')).write_text(json.dumps(info,indent=2,allow_nan=False))
    assert used==set(traces)
    for key in ('before_release','scan_prefix','xml'):
        print(key,'unique',len({r[key] for r in result.values()}),flush=True)


if __name__=='__main__':
    main(Path(sys.argv[1]))

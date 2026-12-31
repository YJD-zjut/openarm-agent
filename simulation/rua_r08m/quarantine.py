"""Independent S004 physical-prefix, intent, mixed-status and isolation review.

Reads immutable manifest members only. In particular a hash match cannot turn
a worker report into a verified dispatch or a stopped trajectory.
"""
import json
import math
import sys
from collections import Counter
from pathlib import Path

from rua_r07bm.cross import ledger, rows, save
from rua_r07m.panda import one, sha, cost


def digest(v):
    return sha(json.dumps(v,sort_keys=True,allow_nan=False).encode())


def proof(op):
    # Field order matters for the earlier harness's repr-based digest.
    r=op['receipt']
    return dict(command_hash=digest(op['cmd']),audit_hash=digest(op),
        execution=r['execution'],revision=op['revision'],steps=r['steps'],status=r['status'],
        first=(r['first'] or {}).get('reason'),stop_confirmed=None)


def review(root):
    run,raw,manifest,reg,ev,history=ledger(root.name,root)
    assert reg['source']=='autonomous' and reg['code'].startswith('7013026f')
    by_id={e['id']:e for e in history}
    def at(key,kind):
        x=by_id[key]
        assert x['kind']==kind
        return x
    audit=rows(raw['control/audit.jsonl'])
    trace=rows(raw['evaluation/a11.jsonl'])
    assert history[-1]['unknown'] and history[-1]['locked']
    ack=one(ev['unverified_ack'])
    stop=ack['execution']
    assert stop.endswith('/259')
    boundaries={e['execution']:e for e in ev['boundary']}
    dispatch={e['execution']:e for e in ev['dispatch']}
    assert len(dispatch)==len(ev['execution'])==len(ev['dispatch'])==len(audit)-1
    assert list(dispatch)==[a['receipt']['execution'] for a in audit[1:]]
    assert set(boundaries)==set(dispatch)-{stop}
    mark=0
    clock=0
    actions=[]
    for op in audit:
        r=op['receipt']
        key=r['execution']
        assert op['start']==clock and op['end']==clock+r['steps']
        assert op['width']==25 and op['scans']==r['steps']*25==len(op['samples'])-1
        if key!='init':
            assert dispatch[key]['cmd']==op['cmd']
            ex=at(key,'execution')
            decision=at(ex['decision'],'decision')
            auth=one([a for a in ev['authorized'] if a['decision']==ex['decision']])
            assert auth['wall_ns']<=dispatch[key]['wall_ns']
            assert auth['before']['id']==decision['intent']['state_id']
            if key==stop:
                assert sha(repr(proof(op)).encode())==ack['received_digest']
            else:
                assert boundaries[key]['proof']==proof(op) and not op['errors']
        group=trace[mark:mark+op['scans']+1]
        for i,(pkt,sample) in enumerate(zip(op['samples'],group,strict=True)):
            terminal=i==op['scans']
            want=[r['steps'],26] if terminal else [i//25+1,i%25+1]
            assert sample['terminal']==terminal and sample['index']==pkt[:2]==want
            assert sample['key']==[key,op['revision']]
            assert abs(sample['time']-(clock*.05+i*.002))<1e-8
            assert pkt[2]==sample['time'] and pkt[3]==sample['fingers']
        actions.append(dict(key=key,action=op['action'],steps=r['steps'],scans=op['scans'],
                            status=r['status'],terminal_s=group[-1]['time']))
        mark+=len(group)
        clock=op['end']
    assert mark==len(trace)
    assert r['execution']==stop and r['status']=='unknown' and r['stop_confirmed'] is None
    assert op['action']=='carry' and r['steps']==1 and op['error']=='contact_latch'
    assert all(x['action']=='carry' for x in group)
    # Infer payload from opposed contact partners at this dispatch. Do not
    # mistake contact of a stationary *other* object for load recontact.
    payload=one(set(b for f,b,ok in group[0]['fingers'] if ok))
    signal=[]
    for x in group:
        obj=x['objects'][str(payload)]
        contacts=[c for c in x['pairs'] if set(c[2:4])=={1,payload}]
        assert len(contacts)==obj['links'].count(1)
        fingers=[f for f,b,ok in x['fingers'] if b==payload and ok]
        signal.append(dict(idx=x['index'],time=x['time'],opposed={f//2 for f in fingers}=={7,8},
            links=obj['links'],clearance_mm=obj['clearance']*1000,
            gaps_mm=[1000*c[4] for c in contacts],tcp_z_m=x['tcp'][2],
            reported_error=x.get('error'),terminal=x['terminal']))
    start=next(i for i,v in enumerate(signal) if v['gaps_mm'])
    assert all(not v['reported_error'] for v in signal[:start])
    assert start==20 and signal[start]['idx']==r['first']['sample']==[1,21]
    assert all(v['reported_error']=='support recontact' and v['gaps_mm'] for v in signal[start:])
    assert all(v['opposed'] for v in signal[start:])
    assert trace[-1]['contact_invalid_since']['index']==[1,21]
    segment=trace[audit[0]['scans']+1:]
    pts=[x['objects'][str(payload)] for x in segment]
    free=[v['clearance'] for x,v in zip(segment,pts)
          if not v['links'] and {f//2 for f,b,ok in x['fingers'] if b==payload and ok}=={7,8}]
    neighbor=one(set(segment[0]['objects'])-{str(payload)})
    ref=segment[0]['objects'][neighbor]['xyz']
    other=max(math.dist(ref,x['objects'][neighbor]['xyz']) for x in segment)
    totals=Counter()
    wires={}
    replies={}
    for i,(p,d,c) in enumerate(zip(ev['preflight'],ev['delivery'],ev['charge'],strict=True),1):
        b=raw[f'{i}.wire']
        assert p['wire']==d['wire']==sha(b) and d['accepted_response']
        assert p['turn']==c['turn']==i and c['status']==200
        assert totals['tokens']==p['spent'] and p['wall_ns']<=d['wall_ns']<=c['wall_ns']
        w=json.loads(b)
        response=json.loads(raw[f'{i}.response'])
        totals.update(cost(w,response,p['expected'],'low'))
        assert totals['tokens']==c['spent']
        wires[i]=w
        replies[i]=one(response['choices'])['message']
    intent=decision['intent']
    turn,act=one([(i,a) for i,m in replies.items() for a in m.get('tool_calls') or []
                  if a['id']==intent['call_id']])
    assert decision['source']=='self' and act['function']['name']==intent['name']=='move'
    args=json.loads(act['function']['arguments'])
    assert args==intent['args'] and args['frame']=='world'
    assert args['xyz_m']==auth['target']['xyz']==op['cmd']['xyz']
    assert auth['target']['quat']==op['cmd']['quat']
    assert ev['delivery'][turn-1]['wall_ns']<=auth['wall_ns']
    tools={t['function']['name']:t['function']['description'] for t in wires[turn]['tools']}
    assert 'Ordinary carry forbids support recontact' in tools['lower_until_support']
    exp=one([e for e in ev['experience'] if e['execution']==stop])
    assert exp['status']=='unknown' and exp['admission']=='unreviewed'
    assert not [e for e in history[history.index(ack)+1:] if e['kind'] in
                {'authorized','execution','dispatch','effect','boundary','decision'}]
    posted=one([m for m in wires[turn+1]['messages'] if m.get('role')=='tool'
                and m.get('tool_call_id')==act['id']])
    receipt=json.loads(posted['content'])['receipt']
    assert receipt==one(ev['isolated'])['receipt'] and receipt['execution']==stop
    assert receipt['unverified_backend_report']['evidence']['reported_first']=='support recontact'
    read=['past_view','last_receipt','read_asset','query_memory','sensor_history','read_review']
    after={}
    for i,w in wires.items():
        if i<=turn:
            continue
        assert sorted(t['function']['name'] for t in w['tools'])==sorted(read)
        after[i]=[c['function']['name'] for c in replies[i].get('tool_calls') or []]
        assert set(after[i])<=set(read)
    follow=one(ev['research_followup'])
    assert follow['wall_ns']>one(ev['isolated'])['wall_ns']
    assert all(not e['result'].get('execution_authorization') and not e['result'].get('executed')
               for e in ev['sensor_result'] if e['wall_ns']>follow['wall_ns'])
    lead=[]
    for i in range(turn-4,turn):
        a=one(replies[i]['tool_calls'])
        rr=one([m for m in wires[i+1]['messages'] if m.get('tool_call_id')==a['id']])
        value=json.loads(rr['content'])
        lead.append(dict(turn=i,tool=a['function']['name'],arguments=json.loads(a['function']['arguments']),
                         receipt=value if a['function']['name']!='observe' else 'see wire 14'))
    assert [v['tool'] for v in lead]==['lower_until_support','gripper','observe','gripper']
    lower=lead[0]['receipt']
    assert lower['execution']==audit[-2]['receipt']['execution'] and audit[-2]['cmd']['until_support']
    assert lower['status']=='motion_completed' and 'pose_without_support' in str(lower)
    assert trace[-27]['objects'][str(payload)]['links']==[]
    assert all(lead[k]['receipt']['reason']=='release_support_unconfirmed' and
               lead[k]['receipt']['status']=='not_started' for k in (1,3))
    assert 'until_support' not in op['cmd']
    out=dict(lead=lead,run=run,manifest=manifest,code=reg['code'],original_task=ev['current_user_task'][0]['task'],
             cost=totals,actions=actions,samples=len(trace),verified_boundaries=len(boundaries),
             first=signal[start],after_first_integrations_including_flagged=op['scans']-start,
             commanded=op['cmd'],selected=act,rule=tools['lower_until_support'],
             move_also_mentions_recontact='recontact' in tools['move'],start_eef=auth['before']['eef'],
             payload_body=payload,air_peak_mm=1000*max(free),neighbor_max_mm=1000*other,
             shift_xy_mm=1000*math.dist(pts[0]['xyz'][:2],pts[-1]['xyz'][:2]),
             trace=signal,worker_proof_reproduces_received_digest=True,unverified=ack,
             experience=exp,op_status=r,received_next_turn=receipt,archive_tools=read,
             calls_after=after,followup=follow,answers=[e['text'] for e in ev['answer']],
             limits='No post-boundary physical evidence. No proof of force, release, stop or recovery. No supervision.')
    save('R08S004.json',out)
    print(run,totals,len(trace),payload,start+1,after,flush=True)


if __name__=='__main__':
    review(Path(sys.argv[1]))

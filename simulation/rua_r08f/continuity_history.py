"""Sealed, evaluator-only observations between releases, further motion and isolation.

A later unknown is NOT converted into a known endpoint by the presence of
simulator samples. No score, policy feedback, episode truncation or labels.
"""
from hashlib import sha256
from math import hypot
from pathlib import Path
import json
import sys

from rua_r05.placement_windows import placement, verify_boxes
from rua_r06.release_withdrawal import measure
from .approach_review import sealed
from .episode_check import check, digest, lines, run_dir, unique


def views(messages):
    """Hashes of the actual on-wire images, including historical/crop parts."""
    return [sha256(p['image_url']['url'].encode()).hexdigest() for m in messages
            if isinstance(m['content'],list) for p in m['content'] if p['type']=='image_url']


def prefix(tag):
    root=run_dir(tag)
    file=sealed(root,Path('rua_r08f')/tag[1:])
    ledger,=root.glob('?'*32+'.jsonl')
    events=lines(file(ledger.name))
    check(events[-1]['kind']=='end','unfinished episode')
    cfg,=[e for e in events if e['kind']=='r05_config']
    check(cfg['scene'] in ('R08Z','R08Y') and cfg['tag']=='R08'+tag,'fixture')
    verify_boxes(file('actual.xml'),cfg['scene'])
    control=lines(file('control/audit.jsonl'))
    ops=lines(file('evaluation/boundary.jsonl'))
    trace=lines(file('evaluation/a11.jsonl'))
    goal=[]
    orders=[]
    proofs=unique([e for e in events if e['kind']=='boundary'],'execution')
    charges=[e for e in events if e['kind']=='charge']
    check([e['turn'] for e in charges]==list(range(1,len(charges)+1)), 'charge order')
    questions={}
    claimed={}
    anchors={}
    turn=0
    for e in events:
        if e['kind'] in ('current_user_task','research_followup'):
            path=Path('rua_r08m')/('next.txt' if goal else 'relocate.txt')
            check(len(goal)<2 and e['task'].endswith(path.read_text().strip()),'wrong instruction')
            goal.append(dict(id=e['id'],start=len(orders),task=e['task'],body=21 if goal else 19))
        if e['kind']=='observation' and 'agentview' in e['cameras']:
            claimed[e['snapshot']]=(e["steps"],max(1,len(goal)))
        if e['kind']=='dispatch':
            check(turn and goal,'write before task')
            orders.append((turn,len(goal),e))
        if e['kind']!='preflight':continue
        turn+=1
        wire=file(f'{turn}.wire')
        check(turn==e['turn'] and e['wire']==digest(wire),'wire')
        request=json.loads(wire.read_bytes())
        ms=request['messages']
        key=goal[-1]['id']
        check(json.loads(ms[1]['content'].split(': ',1)[1].splitlines()[0])['event_id']==key,'task id')
        photos=views(ms)
        for m in ms:
            c=m.get('content')
            if not (isinstance(c,list) and c and c[0].get('text','').startswith('{"snapshot":')):continue
            sid=json.loads(c[0]['text'])['snapshot']['snapshot_id']
            step,g=claimed[sid]
            if g==len(goal) and key not in anchors and len(c)>=3 and c[1].get('text')=='agentview':
                anchors[key]=dict(turn=turn,step=step,snapshot=sid,global_image=views([m])[0])
        response=file(f'{turn}.response')
        r=json.loads(response.read_bytes())
        check(r['usage']['prompt_tokens']==e['expected'] and
              r['usage']['total_tokens']==charges[turn-1]['spent']-e['spent'],'count')
        a=r['choices'][0]['message']
        questions[turn]=dict(goal=len(goal),step=control[len(orders)]['end'],wire=e['wire'],
            response=digest(response),cost=r['usage']['total_tokens'],images=len(photos),
            first_observed_global_present=key in anchors and anchors[key]['global_image'] in photos,
            calls=[x['function']['name'] for x in a.get('tool_calls') or []],report=a.get('content'))
    endpoints=[i for i,r in enumerate(trace) if r['terminal']]
    check(len(orders)+1==len(control)==len(ops)==len(endpoints),'terminal count')
    check([c['receipt'] for c in control]==[c['receipt'] for c in ops],'disagreeing receipts')
    check(control[0]['receipt']['execution']=='init' and control[0]['action']=='reset','reset anchor')
    intervals=[]
    boundaries=[]
    unknown=None
    for i,(t,g,op) in enumerate(orders,1):
        c=control[i]
        r=c['receipt']
        key=r['execution']
        check(key==op['execution'] and c['cmd']==op['cmd'] and c['start']==control[i-1]['end']
              and c['end']-c['start']==r['steps'],'dispatch')
        check(all(row['key'][0]==key for row in trace[endpoints[i-1]+1:endpoints[i]+1]),'foreign row')
        if r['status']=='unknown':
            check(i==len(orders) and events[-1]['unknown'],'write past unknown')
            unknown=dict(turn=t,receipt=r,after_requests=turn-t)
            break
        proof=proofs[key]['proof']
        check(all(proof[k]==r[k] for k in ('steps','status','execution','first')),'boundary')
        b=goal[g-1]
        body=b['body']
        last=trace[endpoints[i]]
        obj=last['objects'][str(body)]
        boundaries.append(dict(goal=g,turn=t,key=key,action=c['action'],step=c['end'],
              xyz=obj['xyz'],xyz_tcp=last['tcp'],links=obj['links'],fingers=last['fingers']))
        if i<2 or control[i-1]['action']!='release' or orders[i-2][1]!=g:continue
        # First boundary following a release. Do not assume this is a retreat or a success.
        rows=trace[endpoints[b['start']]:endpoints[i]+1]
        evidence=placement(rows,body)
        for legacy in ('first_high_time_s','dy_since_high_m','tcp_withdrawal_m'):
            evidence.pop(legacy)
        rel,=[s for s in measure(events,rows)['releases'] if s['execution']==orders[i-2][2]['execution']]
        intervals.append(dict(goal=g,body=body,release_turn=orders[i-2][0],next_turn=t,
            next_action=c['action'],end_step=c['end'],start_step=control[b['start']]['end'],
            net_xy_m=hypot(*evidence['net_m'][:2]),measured=evidence,tcp_from_release=rel))
    check(bool(unknown)==bool(events[-1]['unknown']),'isolation')
    return dict(tag=tag,run=root.name,log_sha=digest(ledger),goals=goal,anchors=anchors,
        windows=intervals,boundaries=boundaries,unknown=unknown,questions=questions,
        scope='Intermediate observations at the first confirmed boundary after each release only. '
              'No final success claim. Image presence measured by exact URI, not attention or understanding.')


if __name__=='__main__':
    print(json.dumps(prefix(sys.argv[1]),ensure_ascii=False,allow_nan=False,indent=1))

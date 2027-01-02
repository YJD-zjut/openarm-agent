"""Read-only R08-F: align sealed calls to physical effects and actually exposed receipts.

Panda in R08Y/Z only. The independent simulator channels stay offline. No
score or supervision computed from a tool status or a single sensor sample.
"""
from pathlib import Path
from collections import Counter
from hashlib import sha256
from itertools import groupby
from math import dist
import gzip, json, sys, re
from .ledger import digest
from rua_r05.exchanges import panda, unique
from rua_r06.reconcile import check, lines
from rua_r08.goals import audit
from rua_r06.session_cost import measure
from rua_r05.placement_windows import partition


def run_dir(tag):
    return Path('runs')/Path(Path('runs/r08-jobs/R08'+tag,'log').read_text().splitlines()[0]).name


def opening(tag):
    d=run_dir(tag)
    wire=json.loads((d/'1.wire').read_bytes())
    raw=wire['messages'][2]['content']
    photos=[sha256(item['image_url']['url'].encode()).hexdigest() for item in raw if item['type']=='image_url']
    check(len(photos)==2,'missing pair')
    # Only mask the run-dependent IDs. Match their internal references, not
    # positions, times, coordinates or differing instructions.
    event=json.loads(wire['messages'][1]['content'].split(': ',1)[1])['event_id']
    root,n=event.split('/')
    shot=json.loads(raw[0]['text'])['snapshot']['snapshot_id']
    for x in (root,shot):
        check(re.fullmatch('[a-f0-9]{32}',x) is not None,'identifier')
    messages=json.dumps(wire['messages']).replace(root,'RUN').replace(shot,'SNAPSHOT')
    mem=lines(Path('runs/r08-memory/'+tag+'.jsonl'))
    check(len({r['key'] for r in mem})==len(mem),'memory keys')
    return dict(scene_model=json.loads(Path('runs/g-attempt-R08'+tag).read_bytes())['scene'],
        xml=digest(d/'actual.xml'),images=photos,raw_wire=digest(d/'1.wire'),
        event=n,normalized_messages=sha256(messages.encode()).hexdigest(),
        tools=sha256(json.dumps(wire['tools']).encode()).hexdigest(),max_tokens=wire['max_tokens'],
        settings={k:v for k,v in wire.items() if k not in ('max_tokens','messages','tools')},
        memory_without_random_keys=sha256(json.dumps([{k:v for k,v in r.items() if k!='key'} for r in mem]).encode()).hexdigest())


def issued(ev):
    """Bind turn to outer call, delegated subcalls and first later exposure."""
    turns={}
    sources={}
    for x in ev:
        if x['kind']=='preflight':
            current=x['turn']
        if x['kind']=='runtime_call' and x['stage']=='committed':
            check(x['cid'] not in turns,'duplicate commit')
            turns[x['cid']]=current
            sources[x['cid']]=x
    intents=unique([r for r in ev if r['kind']=='g2_intent'],'cid')
    results=unique([r for r in ev if r['kind']=='g2_result'],'cid')
    def outer(cid):
        path=[]
        while True:
            check(cid not in path and cid in intents and cid in results,'unbound intent')
            path.append(cid)
            parent=intents[cid]['parent']
            if parent is None:break
            if cid in sources and sources[cid]['origin']=='notebook':
                check(results[cid]['parent']==parent and any(
                    r['kind']=='notebook_rpc' and r['parent']==parent and r['child']==cid
                    and r['turn']==turns[cid] for r in ev),'unbound notebook component')
                break
            check(results[cid]['parent']==parent,'delegation drift')
            cid=parent
        check(cid in turns and sources[cid]['tool']==intents[cid]['tool'],'unowned subcall')
        return turns[cid],list(reversed(path))
    return outer,intents,results


def summarize(ops, events, target, sensor, samples, loads, receipts, route, goal):
    outer,intents,results=route
    key=ops['receipt']['execution']
    link=events[key]
    cid=link['call_id']
    turn,chain=outer(cid)
    low,high=ops['start'],ops['end']
    cells=loads[target][low*25:high*25]
    samples=samples[key]
    check(len(samples)==len(cells)+1 and samples[-1]['terminal'] and
          all(abs(q['time']-c['solve_s'])<1e-8 for q,c in zip(samples,cells))
          and abs(samples[-1]['time']-cells[-1]['post_s'])<1e-8,'clock')
    check(all(q['key'][0]==key for q in samples) and results[cid]['execution']==key,'scope')
    last=samples[-1]
    body=last['objects'][target]
    modes=Counter()
    for q in cells:
        roles='+'.join(sorted({c['role'] for c in q['contacts']})) or 'no_contact'
        modes[roles]+=1
    # Delivery is evidence of availability only. Programs may have only
    # compacted a child result into their parent reply.
    after=[t for t,m in receipts.items() if t>turn and cid in m]
    payload=sensor.get(cid,{}).get('result',{}).get('body',{})
    first=receipts[after[0]][cid] if after else None
    visible=None
    if isinstance(first,dict) and first.get('execution')==key:
        online=first.get('body') or {}
        visible={k:online[k] for k in ('contact_checks','gap_m','steps') if k in online}
        check(all(payload[k]==v for k,v in visible.items()),'receipt changed')
    return dict(task=goal,body=int(target),execution=key,turn=turn,action=ops['action'],
        via=[intents[c]['tool'] for c in chain],call_ids=chain,cmd=ops['cmd'],
        start=low,end=high,status=link['status'],terminal_xyz=body['xyz'],terminal_tcp=last['tcp'],
        object_delta_m=[b-a for a,b in zip(samples[0]['objects'][target]['xyz'],body['xyz'])],
        clearance_end_m=body['clearance'],terminal_links=sorted(set(body['links'])),
        solve_roles=modes,first_later_direct_tool_turn=after[0] if after else None,
        exposed_receipt_fields=visible)


def audit_sealed(tag):
    root=run_dir(tag)
    ev=lines(next(root.glob('?'*32+'.jsonl')))
    check(ev[-1]['kind']=='end' and not ev[-1]['unknown'],'closed, no unknown only')
    control=lines(root/'control/audit.jsonl')
    exchange=panda(ev,control)
    goals=audit(root)
    costs=measure(root)
    check(len(goals['windows']) and goals['windows'][0]['body']==19,'WEST')
    loads={}
    for body,suffix in (('19',''),('21','-21')):
        with gzip.open(root/('evaluation/loads'+suffix+'.jsonl.gz')) as f:
            data=list(map(json.loads,f))
        check(len(data)==control[-1]['end']*25 and
           all(x['target']==body and abs((i+1)*.002-x['post_s'])<1e-8 for i,x in enumerate(data)),'loads')
        loads[body]=data
    phases={k:(str(g['body']),n) for n,g in enumerate(goals['windows'],1) for k in g['dispatches']}
    check(set(phases)==set(exchange),'unaccounted action')
    series=lines(root/'evaluation/a11.jsonl')
    snapshots={key:list(vs) for key,vs in groupby(series,lambda r:r['key'][0])}
    receipts={}
    for turn in range(1,costs['main']['requests']+1):
        w=json.loads((root/f'{turn}.wire').read_bytes())
        receipts[turn]={r['tool_call_id']:json.loads(r['content']) for r in w['messages'] if r['role']=='tool'}
    sensor=unique([x for x in ev if x['kind']=='receipt'],'call_id')
    parents=issued(ev)
    operations=[]
    for op in control[1:]:
        body,phase=phases[op['receipt']['execution']]
        operations.append(summarize(op,exchange,body,sensor,snapshots,loads,receipts,parents,phase))
    split=next((i for i,r in enumerate(ev) if r['kind']=='research_followup'),len(ev))
    before,after=partition(series,ev[:split],ev[split:])
    preservation=None
    if after and len(goals['windows'])==2:
        pre=after[0]['objects']['19']['xyz']
        preservation=dict(first_pose=pre,peak_displacement_m=max(dist(pre,r['objects']['19']['xyz']) for r in after),
            n_samples=len(after),finger_contacts=sum(any(b==19 for _,b,_ in r['fingers']) for r in after),
            off_table_samples=sum(1 not in r['objects']['19']['links'] for r in after))
    orig=opening('S015')
    candidate=opening(tag)
    return dict(run=root.name,scene=candidate['scene_model'],original=orig,candidate=candidate,
        opening_differences=[k for k in orig if orig[k]!=candidate[k]],
        linked=operations,preservation=preservation,
        scope='Measured task-window effects, solve roles and direct tool availability only. No model attribution or success from a contact alone.')


if __name__=='__main__':
    print(json.dumps(audit_sealed(sys.argv[1]),indent=1,allow_nan=False))

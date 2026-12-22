"""Offline H08. Distinguish capture, client dispatch, readiness and actual use."""
import json
from pathlib import Path
from hashlib import sha256

from rua_r05.signal_history import one, check, verify
from rua_r05.exchanges import panda
from r01_a11_score import SIDE
import numpy as np
from r04b_watchdog import observe


def timeline(events,clock,packets):
    begin=[x for x in clock if x['kind']=='transfer_begin']
    end=[x for x in clock if x['kind']=='transfer_end']
    check(len(begin)==len(end)<=1,'transfer clock')
    use={}
    for e in events:
        if e['kind'] not in ('consume_intent','consume_revision'):
            continue
        p=e['result']['packet']
        n=p['epoch']
        check(n not in use and packets[n]==p and p['ready_ns']<=e['wall_ns'],'consume identity/order')
        use[n]=dict(action=e['result']['kind'],ns=e['wall_ns'],stage=e['kind'])
    if not begin:
        return dict(transfer=None,consumed=use)
    a,b=begin[0],end[0]
    check(a['execution']==b['execution'] and a['ns']<b['ns'] and a['step']<b['step'],'transfer identity/order')
    first=one(e for e in events if e['kind']=='first_return')
    check(b['step']==first['state']['steps'] and b['ns']<=first['wall_ns'],'first receipt')
    change=[x for x in clock if x['kind']=='renderer_change_after_sample']
    rows=[]
    for n,p in packets.items():
        src=p['source']
        t=dict(capture=src['capture_ns'],received=src['received_ns'],send=p['send_ns'],
               response=p['response_ns'],ready=p['ready_ns'],consume=use.get(n,{}).get('ns'))
        check(t['capture'] is None or t['capture']<=t['received'],'capture order')
        check(t['received']<=t['send']<=t['response']<=t['ready'],'response order')
        def during(v):
            return None if v is None else a['ns']<=v<b['ns']
        rows.append(dict(epoch=n,step=src['step'],call=p['call'],tokens=p['spent'],
                         after_render_edit=any(src['step']>x['step'] for x in change),
                         during_transfer={k:during(v) for k,v in t.items()},
                         relative_to_end_ms={k:None if v is None else (v-b['ns'])/1e6 for k,v in t.items()},
                         consumed=use.get(n)))
    return dict(transfer=[a,b],changes=change,requests=rows,
                first_return_ns=first['wall_ns'],revoke=[x for x in clock if x['kind']=='revoke'])


def watch_trace(root,clock,a,b,spec):
    samples=[r for r in clock if r['kind']=='watch_sample']
    stops=[r for r in clock if r['kind']=='revoke']
    if spec is None:
        check(not samples and not stops and b['brake'] is None,'undelegated brake')
        return []
    last=b['brake']['step'] if b['brake'] else b['step']
    check([r['step'] for r in samples]==list(range(a['step']+1,last+1)),'watch coverage')
    for r in samples:
        with np.load(root/f"frame-{r['step']}.npz",allow_pickle=False) as z:
            check(int(z['step'])==r['step'] and int(z['capture_ns'])<=r['ns'],'sample identity')
            signal=observe(z['agentview'],spec)
        check(r['execution']==a['execution'] and all(r[k]==v for k,v in signal.items()),'watch pixels')
    changed=[r for r in samples if r['changed']]
    if b['brake']:
        stop=one(stops)
        check(stop['execution']==a['execution'] and stop['brake']==b['brake'] and
              one(changed)['step']==stop['step']==last and
              changed[0]['ns']<=stop['ns']<=b['ns'],'brake evidence')
    else:
        check(not stops and not changed,'unaccounted watch event')
    return samples


def audit(root):
    root=Path(root)
    hashes={}
    def lines(p):
        raw=(root/p).read_bytes()
        hashes[str(p)]=sha256(raw).hexdigest()
        return list(map(json.loads,raw.splitlines()))
    events=lines(one(root.glob('?'*32+'.jsonl')).name)
    check(events[-1]['kind']=='end' and not any(events[-1][k] for k in ('locked','unknown')),'not closed')
    clock=lines('clock.jsonl')
    controls=lines('control/audit.jsonl')
    linked=panda(events,controls)
    count=len(list(root.glob('*.wire')))
    check(count==len(list(root.glob('candidate-*.json')))==len(list(root.glob('*.response')))>0,'request coverage')
    packets={}
    for n in range(1,count+1):
        p=one(lines(f'candidate-{n}.json'))
        check(p['epoch']==n,'request order')
        hashes[f'source-{n}']=verify(root,p,transport=True)
        for suffix,key in [('wire','wire'),('response','response_sha')]:
            hashes[f'{n}.{suffix}']=p[key]
        packets[n]=p
    result=timeline(events,clock,packets)
    info=one(e for e in events if e['kind']=='matched_watch')
    result.update(run=root.name,tag=info['tag'],root_tokens=sum(p['spent'] for p in packets.values()),
                  calls=count,hashes=hashes,terminal=events[-1],control_steps=controls[-1]['end'],
                  task_success=None,learning_eligibility=None)
    if not result['transfer']:
        result['calls_without_transfer']=[p['call'] for p in packets.values()]
        return result
    a,b=result['transfer']
    op=one(c for c in controls if c['receipt']['execution']==a['execution'])
    check((a['step'],b['step'])==(op['start'],op['end']),'control bounds')
    intent=one(e for e in events if e['kind']=='consume_intent')['result']['packet']
    check(linked[a['execution']]['call_id']==intent['call'][0],'first shift binding')
    result['watch']=op['cmd'].get('watch_pixel')
    result['watch_samples']=watch_trace(root,clock,a,b,result['watch'])
    if result['watch']:
        check(result['watch']['pixel']==intent['call'][2]['watch_xy'],'watch selection')
        check(op['watch_result']['brake']==b['brake'],'brake binding')
    result['physical_calls']=[dict(execution=k,call_id=v['call_id'],status=v['status'])
                              for k,v in linked.items() if any(p['call'] and p['call'][0]==v['call_id'] for p in packets.values())]
    rows=lines('evaluation/a11.jsonl')
    terminal=[r for r in rows if r['terminal']]
    obj={}
    for c,r in zip(controls,terminal,strict=True):
        check(round(r['time']*20)==c['end'],'control time')
        obj[c['end']]=r['objects']['19']['xyz']
    def dx(i,j):
        return [(x-y)*1000 for x,y in zip(obj[j],obj[i])]
    def supported_by_hand(r):
        return not r['objects']['19']['links'] and {SIDE[g] for g,k,ok in r['fingers'] if k==19 and ok}=={0,1}
    samples=[r for r in rows if r['time']>=a['sim']]
    check(bool(samples),'physical window')
    result.update(first_mm=dx(a['step'],b['step']),final_mm=dx(a['step'],max(obj)),
                  drift_from_pick_mm=dx(81,a['step']),samples=len(samples),
                  not_free_opposed_samples=sum(not supported_by_hand(r) for r in samples))
    return result


if __name__=='__main__':
    import sys
    print(json.dumps([audit(d) for d in sys.argv[1:]],indent=2,allow_nan=False))

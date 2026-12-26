"""R06-B Monitor. No new inference. Reuse original physical reconciliation."""
from .signal_review import audit,load,images,OUT,one
import numpy as np
import json,sys,io,hashlib


def check(n):
    tag=f'R06S{n:03}'
    audit(n)
    report=json.loads((OUT/(tag+'.json')).read_bytes())
    c=load(tag)
    def raw(name):return c['content'][c['run']+'/'+name]
    ledger=c['log']
    events=lambda name:[e for e in ledger if e['kind']==name]
    clock=list(map(json.loads,raw('clock.jsonl').splitlines()))
    requests={e['turn']:json.loads(raw(str(e['turn'])+'.wire')) for e in events('preflight')}
    delivered=[]
    for t,w in requests.items():
        for msg in w['messages']:
            content=msg.get('content')
            if msg['role']=='user' and isinstance(content,list) and content:
                text=content[0].get('text','')
                if text.startswith('Historical dual image during this command'):
                    delivered.append((t,text,msg))
    rows=[]
    for event in events('latest_window'):
        if not event['projected']:continue
        key=event['execution']
        operation=one(x for x in report['rows'] if x['id']==key)
        first,last=operation['from_step'],operation['to_step']
        assert (first,last)==(event['start'],event['end'])
        pub=[x for x in clock if x['kind']=='publish' and first<x['step']<=last]
        last_stage=event['stages'][-1]
        step=last_stage['step']
        assert step==max(x['step'] for x in pub)==max(event['seen'])
        data=raw(f'r05-frame-{step}.npz')
        h='sha256:'+hashlib.sha256(data).hexdigest()
        assert last_stage['evidence']==h
        matches=[(t,m) for t,text,m in delivered if h in text]
        t,m=matches[0]
        assert all(m==msg for _,msg in matches)
        assert t==operation['turn']+1
        with np.load(io.BytesIO(data),allow_pickle=False) as a:
            assert a['step']==step and a['capture_ns']==last_stage['capture_ns']
            pair=list(images(m))
            assert len(pair)==2
            for im,k in zip(pair,('agentview','robot0_eye_in_hand')):
                assert np.array_equal(im,a[k])
            for k,v in json.loads(m['content'][0]['text'].split('permission. ')[1]).items():
                assert np.array_equal(a[k],v)
        now=last_stage['ready_ns']
        inp=[x for x in clock if x['kind']=='input' and first<x['step']<=last]
        assert len(inp)==last-first
        assert event['started_ns']<=last_stage['capture_ns']<=pub[-1]['ns']<=last_stage['received_ns']<=now<=event['wall_ns']<=events('preflight')[t-1]['wall_ns']
        assert event['returned_ns']<=event['wall_ns']
        nxt=next((x for x in report['rows'] if x['turn']>=t),None)
        ctrl=next((x for x in clock if x['kind']=='input' and x['step']==last+1),None)
        rows.append(dict(execution=key,mode=event['mode'],step=step,turn=t,remaining=[x['step'] for x in inp if x['ns']>now],
            ready_minus_return_ms=(now-event['returned_ns'])/1e6,
            next_dispatch=nxt and nxt['id'],next_decision_turn=nxt and nxt['turn'],
            capture_to_next_control_ms=(ctrl['ns']-last_stage['capture_ns'])/1e6 if nxt and ctrl else None))
    assert len(set(x[1] for x in delivered))==len(rows)
    changes=[x for x in clock if x['kind']=='renderer_change_after_sample']
    out=dict(rows=rows,changes=changes,unavailable=events('latest_unavailable'),
        generated=sum(json.loads(raw(f'{t}.response'))['usage']['completion_tokens'] for t in requests),
        monitors=len(events('monitor_request')))
    (OUT/(tag+'-delivery.json')).write_text(json.dumps(out,indent=2))
    print(tag,len(rows),out['generated'],changes,flush=True)


for n in sys.argv[1:]:check(int(n))

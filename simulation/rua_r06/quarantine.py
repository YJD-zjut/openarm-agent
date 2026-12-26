"""Post-exit audit only. Never upgrade the unverified suffix to an execution receipt."""
from pathlib import Path
import sys,json,hashlib
from rua_r05.exchanges import panda,unique
from rua_r06.reconcile import check,lines,bind


def audit_tail(events,ops):
    last=events[-1]
    check(last['kind']=='end' and last['locked'] is True and last['unknown'] is True,'terminal')
    index=unique(events,'id')
    check(all(e['id']==events[0]['id'].split('/')[0]+'/'+str(i)
              for i,e in enumerate(events,1)),'ledger sequence')
    ack,=[e for e in events if e['kind']=='unverified_ack']
    key=ack['execution']
    x=index[key]
    start=events.index(x)
    tail=events[start:]
    check(x['kind']=='execution' and ack['reported_status']=='unknown','execution')
    check([e['kind'] for e in tail if e['kind'] in
           ('execution','dispatch','unverified_ack','boundary','effect','experience','authorized')]==
           ['execution','dispatch','unverified_ack','experience'],'no subsequent writer')
    exp,=[e for e in tail if e['kind']=='experience']
    check(exp['execution']==key==tail[1]['execution'] and exp['status']=='unknown','experience')
    row=ops[-1]
    check(row['receipt']['execution']==key and row['cmd']==tail[1]['cmd'] and
          row['receipt']['status']=='unknown' and row['receipt']['first']['reason']==ack['reported_first'],'worker')
    valid=panda(events[:start]+[last],ops[:-1])
    return dict(prefix_count=len(valid),unknown=key,worker_only=row['receipt'],
                reported=ack,not_for_supervision=True)


def raw_sample(x):
    """No target inference from a fixed body index; preserve all object keys."""
    return dict(t=x['time'],error=x['error'],index=x['index'],fingers=x['fingers'],
                objects={body:dict(clearance=obj['clearance'],links=obj['links'])
                         for body,obj in x['objects'].items()})


def review(root,shadow):
    events=lines(next(root.glob('?'*32+'.jsonl')))
    ops=lines(root/'control/audit.jsonl')
    result=audit_tail(events,ops)
    key=result['unknown']
    rows=[x for x in lines(root/'evaluation/a11.jsonl') if x['key'][0]==key]
    result['raw_sample_schema']='objects-by-body-v2'
    result['raw_samples']=[raw_sample(x) for x in rows]
    totals=[0]*4
    last=0
    for e in events:
        if e['kind']!='preflight':continue
        n=e['turn']
        check(n==last+1 and e['spent']==totals[0],'request')
        last=n
        check(hashlib.sha256((root/f'{n}.wire').read_bytes()).hexdigest()==e['wire'],'wire')
        r=json.loads((root/f'{n}.response').read_bytes())
        u,t=r['usage'],r['timings']
        check(u['prompt_tokens']==e['flat']==t['cache_n']+t['prompt_n'] and
              u['total_tokens']==e['flat']+u['completion_tokens'],'tokens')
        totals=[a+b for a,b in zip(totals,[u['total_tokens'],t['cache_n'],t['prompt_n'],u['completion_tokens']])]
    check(totals[0]==[e for e in events if e['kind']=='charge'][-1]['spent'],'charge')
    result.update(turns=last,total=totals[0],cached=totals[1],fresh=totals[2],generated=totals[3])
    feed=lines(shadow)
    check(feed[0]['run']==root.name and feed[-1]['kind']=='detach','observer')
    clock=lines(root/'clock.jsonl')
    cut=next(i for i,c in enumerate(clock) if c.get('execution')==key)
    prefix={c['step'] for c in clock[:cut] if c['kind']=='publish'}
    packets=[e for e in feed if e['kind']=='queued']
    check([e['source']['step'] for e in packets]==[c['step'] for c in clock if c['kind']=='publish']
          and len(packets)==feed[-1]['frames'],'frame sequence')
    entries=[e for e in packets if e['source']['step'] in prefix]
    # Derived prefix count. Never substitute a boundary for the unverified operation.
    frames=bind(events[:events.index(next(e for e in events if e['id']==key))],clock[:cut],
                [feed[0],*entries,dict(kind='detach',frames=len(entries))])
    result.update(frames=len(packets),prefix_frames=len(frames),
                  received_during_prefix=sum(f['before_receipt'] and not f['backlog'] for f in frames))
    return result


if __name__=='__main__':print(json.dumps(review(*map(Path,sys.argv[1:])),indent=2))

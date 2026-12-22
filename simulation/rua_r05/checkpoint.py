"""Read-only Panda archive reconciliation. Never restores a controller or queues work."""
import json
import math
from pathlib import Path
from hashlib import sha256

from rua_r05.exchanges import panda


def inspect_episode(events, audits, terminals):
    if not events or events[0]['kind']!='start' or events[0]['body']!='Panda.sim':
        raise ValueError('not a Panda episode')
    episode=events[0]['id'].split('/')[0]
    for i,e in enumerate(events,1):
        if e['id']!=f'{episode}/{i}' or (e['kind']=='end' and i!=len(events)):
            raise ValueError('ledger order')
    end=events[-1]
    if end['kind']!='end' or end.get('unknown') is not False:
        raise ValueError('unfinished or unknown execution')
    links=panda(events,audits)
    if not audits or len(audits)!=len(terminals) or len(audits)!=len(links)+1:
        raise ValueError('missing or extra segment')
    order=['init']+[e['id'] for e in events if e['kind']=='execution']
    observations={e['operation']:e for e in events if e['kind']=='observation'}
    rows=[]
    steps=0
    for i,(a,t,key) in enumerate(zip(audits,terminals,order)):
        receipt=a['receipt']
        state=a['end46']
        n=receipt['steps']
        if not (a['op46']==i and a['start']==steps and type(n) is int and n>=0
                and a['end']==steps+n and not a['errors']
                and receipt['execution']==key and t['key']==[key,a['revision']]
                and t['terminal'] is True
                and t['time']==state['time'] and t['index']==[n,a['width']+1]):
            raise ValueError('worker/terminal mismatch at '+str(i))
        steps+=n
        obs=observations[i]
        if obs['steps']!=steps:raise ValueError('observation counter')
        effect=links[key]['effect'] if i else None
        if not effect and (a['error'] or t['error']):
            raise ValueError('initialization error')
        if effect and not (effect['reason']==a['error']
                           and (not t['error'] or effect['status']=='interrupted')
                           and effect['steps']==steps and effect['operation_number']==i
                           and effect.get('actual_steps',n)==n
                           and effect.get('measured_time',state['time'])==state['time']):
            raise ValueError('effect counter')
        # Different data sources; never snap one to the other, even at equal time.
        rows.append(dict(operation=i,execution=key,observation=obs['id'],
                         snapshot=obs['snapshot'],steps=steps,delta_steps=n,
                         stage=effect and effect['stage'],status=effect and effect['status'],
                         reason=effect and effect['reason'],stop_confirmed=receipt['stop_confirmed'],
                         terminal_error=t['error'],terminal_tcp=t['tcp'],worker=state,
                         position_difference_mm=1000*math.dist(state['eef'],t['tcp'])))
    isolated=any(e['kind']=='isolated' for e in events)
    return dict(disposition='isolated' if end.get('locked') is not False or isolated else 'historical_only',
                locked=end.get('locked'),segments=rows)


def sample_groups(samples, audits):
    it=iter(samples)
    for a in audits:
        w=a['width']
        n=a['receipt']['steps']
        key=[a['receipt']['execution'],a['revision']]
        last=[]
        for j in range(n*w):
            s=next(it,None)
            if not s or s['key']!=key or s['terminal'] or s['index']!=[j//w+1,j%w+1]:
                raise ValueError('sample gap or identity')
            if j>=(n-1)*w:
                last.append(s)
        terminal=next(it,None)
        if not terminal:raise ValueError('missing terminal')
        yield terminal,last
    if next(it,None) is not None:raise ValueError('extra samples')


def read(root):
    root=Path(root)
    hashes={}
    def rows(path):
        data=path.read_bytes()
        hashes[str(path.relative_to(root))]=sha256(data).hexdigest()
        return map(json.loads,data.splitlines())
    result=dict(run=root.name,authority='none',replay=False,live_body_verified=False,
                input_sha256=hashes)
    try:
        ledger,=root.glob('?'*32+'.jsonl')
        events=list(rows(ledger))
        if events[0]['id']!=ledger.stem+'/1':raise ValueError('ledger identity')
        audits=list(rows(root/'control/audit.jsonl'))
        groups=list(sample_groups(rows(root/'evaluation/a11.jsonl'),audits))
        terminals=[t for t,_ in groups]
        summary=inspect_episode(events,audits,terminals)
        trace=list(rows(root/'evaluation/trace.jsonl'))
        if len(trace)!=audits[-1]['end'] or any(t['step']!=i for i,t in enumerate(trace,1)):
            raise ValueError('trace discontinuity')
        from r01_shadow import Static
        xml=root/'actual.xml'
        hashes['actual.xml']=sha256(xml.read_bytes()).hexdigest()
        model=Static(xml)
        for row,(_,last) in zip(summary['segments'],groups):
            matches=[s for s in last if s['tcp']==row['worker']['eef']]
            row['equal_position_samples']=[dict(index=s['index'],time=s['time']) for s in matches]
            state=trace[row['steps']-1]['state']
            if state[0]!=row['worker']['time']:raise ValueError('trace time')
            model.reset(state[1:1+model.m.nq])
            site=model.d.site_xpos[model.site].tolist()
            row.update(trace_site=site,
                       trace_to_worker_mm=1000*math.dist(site,row['worker']['eef']),
                       trace_to_terminal_mm=1000*math.dist(site,row['terminal_tcp']))
        result.update(summary)
    except (OSError,KeyError,ValueError,IndexError,TypeError) as exc:
        result.update(disposition='unresolved',reason=str(exc))
    return result


if __name__=='__main__':
    import sys
    print(json.dumps([read(p) for p in sys.argv[1:]],indent=2,allow_nan=False))

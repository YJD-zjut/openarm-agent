"""No writer: control boundaries, actual velocity and timing, raw intent and optical evidence."""
import json,gzip,sys,math
from r04_result import rows,events,root,SIDE
from r03g_ledger import audit

def score(tag):
    d=root/tag
    log=events(tag)
    meta=audit(tag,False)
    sha=json.loads((d/'files.json').read_bytes())
    times=rows(d/'clock.jsonl')
    samples={a['step']:a for a in times if a['kind']=='sample'}
    cl={a['step']:a for a in times if a['kind']=='input'}
    packets=[]
    for n in range(1,1+meta['requests']):
        p=json.loads((d/f'candidate-{n}.json').read_bytes())
        j=p['source']['step']
        k=p['source'].get('file') or ('tap.npz' if j==75 else f'frame-{j}.npz')
        assert p['epoch']==n and p['source']['evidence']=='sha256:'+sha[k]
        assert p['wire']==sha[f'{n}.wire'] and p['response_sha']==sha[f'{n}.response']
        assert (p['source']['capture_ns'] or 0)<=p['source']['received_ns']<=p['send_ns']<=p['response_ns']<=p['ready_ns']
        packets.append(dict(step=j,call=p['call'],sent=p['send_ns'],ready=p['ready_ns'],capture=p['source']['capture_ns']))
    summary=dict(tag=tag,meta=meta,terminal=log[-1],requests=packets,
        observations=[x for x in times if x['kind'] in ('renderer_change_after_sample','watch_sample','revoke')],
        consumption=[(e['kind'],e['wall_ns']) for e in log if e['kind'] in ('consume_intent','consume_revision')])
    begins=[e for e in times if e['kind']=='transfer_begin']
    if not begins:return summary
    first,=begins
    last,=[e for e in times if e['kind']=='transfer_end']
    start=first['step'];end=last['step']
    assert first['execution']==last['execution']
    a=rows(d/'control/audit.jsonl')
    row,=[e for e in a if e['receipt']['execution']==first['execution']]
    assert (start,end)==(row['start'],row['end'])
    assert gzip.decompress((d/'boundary.jsonl.gz').read_bytes())==(d/'control/audit.jsonl').read_bytes()
    terminal=[x for x in map(json.loads,gzip.open(d/'a11.jsonl.gz')) if x['terminal']]
    obj={c['end']:x['objects']['19']['xyz'] for c,x in zip(a,terminal,strict=True)}
    def held(x):
        return not x['objects']['19']['links'] and {SIDE[g] for g,b,ok in x['fingers'] if b==19 and ok}=={0,1}
    def dx(j):return [round((v-w)*1000,5) for v,w in zip(obj[j],obj[start])]
    def speeds(i,j):
        return [round(20000*math.dist(samples[k-1]['eef'],samples[k]['eef']),4) for k in range(i+1,j+1)]
    b=last['brake']
    if b:
        assert row['watch_result']['brake']==b
        revoked,=[k for k in times if k['kind']=='revoke']
        n=b['step']
        assert samples[n]['ns']<=revoked['ns']<=cl[n+1]['ns']
        summary.update(brake_step=n,brake_trace_mm_s=speeds(n-1,end),
                       tcp_excursion_after_revoke_mm=1000*max(math.dist(samples[j]['eef'],samples[n]['eef']) for j in range(n,end+1)))
    return dict(summary,start=start,end=end,return_ns=last['ns'],first_mm=dx(end),total_mm=dx(max(obj)),
                opposed_air_all_boundaries=all(held(x) for x in terminal if x['time']>=start*.05-1e-8),
                tail_mm_s=speeds(max(start,max(obj)-5),max(obj)),extra_effects=[e['status'] for e in log if e['kind']=='g2_result' and e['status']!='motion_completed'])
if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([score(k) for k in sys.argv[1:]],indent=2))

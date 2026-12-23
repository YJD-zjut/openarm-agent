"""Offline S022/23 and D165-167 comparison. Never run proposed programs."""
import hashlib,json,os,tarfile
from pathlib import Path
d=Path(os.environ['OPENARM_SIM_ROOT'])/'R05M-sources/I01-D165'
sha=lambda b:hashlib.sha256(b).hexdigest()
with tarfile.open(d/'parents.tar.xz') as t:
    parents={Path(m.name).name:t.extractfile(m).read() for m in t if m.isfile()}
assert len(parents)==8
out={'parent':sha((d/'parents.tar.xz').read_bytes()),'cases':[]}
for session,turn in ((22,79),(23,76)):
    with tarfile.open(d.parent/f'S0{session}-subset.tar.xz') as t:
        ledger,=[m for m in t if m.isfile() and len(Path(m.name).stem)==32 and m.name.endswith('.jsonl')]
        events=list(map(json.loads,t.extractfile(ledger)))
        for n in [turn,turn+1]:
            wire=sha(parents[f'{n}.wire'])
            assert parents[f'{n}.response']==t.extractfile(str(Path(ledger.name).parent/f'{n}.response')).read()
            i,=[j for j,e in enumerate(events) if e['kind']=='preflight' and e['turn']==n]
            assert events[i]['wire']==wire
            end=next((j for j in range(i+1,len(events)) if events[j]['kind']=='preflight'),len(events))
            ack,=[e for e in events[i:end] if e['kind']=='delivery' and e['wire']==wire]
            assert ack['accepted_response'] is True
        out[str(session)]=events[-1]
        if session==22:source=events
base=json.loads(parents['77.wire'])
def calls(b):
    return json.loads(b)['choices'][0]['message']['tool_calls']
def names(c):
    return [a['function']['name'] for a in c]
query,=[a for a in calls(parents['76.response']) if a['function']['name']=='query_memory']
assert query['id']==base['messages'][-1]['tool_call_id']
out['original']=names(calls(parents['77.response']))
for p in json.loads((d/'manifest.json').read_bytes()):
    tag=p['tag']
    read=lambda ext:(d/(tag+'.'+ext)).read_bytes()
    wb,rb=read('wire'),read('response')
    w,r,m=map(json.loads,(wb,rb,read('json')))
    assert p.items()<=m.items() and sha(wb)==p['sha'] and sha(rb)==m['response_sha']
    assert calls(rb)==m['calls'] and w['max_tokens']==p['limit']
    u=r['usage']
    assert u['prompt_tokens']==p['prompt'] and u['total_tokens']==m['total']==p['prompt']+u['completion_tokens']
    assert p['prompt']+p['limit']==32760
    last=w['messages'][-1]
    results=json.loads(last['content'])['memory']['results']
    if tag=='D165':
        assert wb==parents['77.wire'] and not results
    last['content']=base['messages'][-1]['content']
    w['max_tokens']=base['max_tokens']
    assert w==base
    if tag=='D166':
        raw,=results
        record=raw['record']
        old,=[a for a in calls(parents['79.response']) if a['id']==record['key']]
        content=record['value']['content']
        assert content['request']==dict(tool=old['function']['name'],arguments=json.loads(old['function']['arguments']))
        reply,=[json.loads(x['content']) for x in json.loads(parents['80.wire'])['messages'] if x.get('tool_call_id')==old['id']]
        assert reply==content['feedback']
        points=reply['output']['result']
        assert len(points)==8
        snaps=set()
        for pt,c in zip(points,reply['components'],strict=True):
            cid=c['call_id']
            a,=[e['args'] for e in source if e['kind']=='component' and e['child']==cid]
            v,=[e['result'] for e in source if e['kind']=='receipt' and e['call_id']==cid]
            assert a==v['query'] and a['camera']=='agentview' and c['tool']=='surface_point'
            assert pt==dict(px=[a['x'],a['y']],world=v['world_m'],span=v['depth_span_m'])
            snaps.add(a['snapshot_id'])
        assert len(snaps)==1
    if tag=='D167':
        scoped,=results
        derived=scoped['record']['value'].pop('derived_candidate')
        assert scoped==raw
        spans=[pt['span'] for pt in points]
        assert [min(spans),max(spans)]==derived['local_depth_span_range_m']
        assert [max(a)-min(a) for a in zip(*(pt['world'] for pt in points))]==derived['world_range_m']
        out['derived']=derived
    out['cases'].append(dict(tag=tag,input=sha(wb),response=sha(rb),calls=names(calls(rb)),usage=u,seconds=m['seconds']))
assert sum(c['usage']['total_tokens'] for c in out['cases'])==66487
Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2))
print(out['original'],[c['calls'] for c in out['cases']])

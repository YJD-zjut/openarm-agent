"""Inspect external evidence available to the last report. No text-based grading."""
import json,sys,gzip,hashlib
from r03f_evidence import events,root
from r03f_phases import phases
from rua_f.loads import channels

from r03f_duplex_report import check

def facts(tag):
    d=root/tag
    e=events(tag)
    last=[x for x in e if x['kind']=='answer' and x.get('report_only')]
    if not last:return dict(report_only=False)
    answer,=last
    num=str(answer['turn'])
    w=json.loads((d/(num+'.wire.refs')).read_bytes())
    assert not w.get('tools')
    manifest=json.loads((d/'files.json').read_bytes())
    assert any(x['kind']=='delivery' and x['accepted_response'] and x['wire']==manifest[num+'.wire'] for x in e)
    assert answer['text']==json.loads((d/(num+'.response')).read_bytes())['choices'][0]['message']['content']
    bodies=[]
    for m in w['messages']:
        if m['role']!='tool':continue
        r=json.loads(m['content'])
        b=r.get('body')
        if b:
            cid=m['tool_call_id']
            match,=[x for x in e if x['kind']=='receipt' and x['call_id']==cid]
            assert b==match['result']['body']
            bodies.append({k:b[k] for k in ('gap_m','steps','contact_checks')})
    path='evaluation/loads.jsonl.gz'
    assert hashlib.sha256((d/path).read_bytes()).hexdigest()==manifest[path]
    loads=list(map(json.loads,gzip.open(d/path)))
    p=phases(tag)
    n=p['registered_detail']['steps']
    assert len(loads)==25*n
    hand,table,other,_=zip(*(channels(x,[0,0,1]) for x in loads[-25:]))
    return dict(report_only=True,turn=answer['turn'],steps=n,tool_bodies=bodies,
       historical_duals=sum(isinstance(m.get('content'),list) and m['content'][0].get('text','').startswith('Historical only.') for m in w['messages']),
       jaw_dispatch=[x['cmd']['grip'] for x in e if x['kind']=='dispatch' and 'grip' in x['cmd']],
       table_range_N=[min(table),max(table)],hand_range_N=[min(hand),max(hand)],
       last=p['phases'][-1],verified=p['registered_detail'])
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    for tag in sys.argv[1:]:
        report=check(tag) if tag in ('FS25','FS26') else facts(tag)
        print(json.dumps(report,allow_nan=False))

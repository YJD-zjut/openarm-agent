"""Separate the free continuation from the already validated lift."""
import sys,json,gzip
from r03f_evidence import events,root
from r03e_wire import audit
from r03d_place_score import score

def check(tag):
    e=events(tag)
    w=audit(tag)
    marker,=[x for x in e if x['kind']=='matched_prefix']
    base=marker['steps']
    trace='evaluation/trace.jsonl'
    assert base==91 and (root/tag/trace).read_bytes().startswith((root/'FS09'/trace).read_bytes())
    es=e[e.index(marker)+1:]
    calls=[x['intent']['name'] for x in es if x['kind']=='decision']
    assert calls[0]=='observe'
    assert all(x['source']=='replay' for x in e[:e.index(marker)] if x['kind']=='decision' and x['intent']['name'] in ('gripper','move'))
    a=score(tag)
    strict=None if a.get('short_observation') or e[-1]['unknown'] else a['verified']
    x=list(map(json.loads,gzip.open(root/tag/'a11.jsonl.gz')))
    start=[r for r in x if r['terminal'] and abs(r['time']-4.55)<1e-8][-1]
    def pos(r):return r['objects']['19']['xyz'][0]
    return dict(tag=tag,cost=w['totals'],requests=len(w['turns']),span=w['span_s'],
        prefix=base,suffix=w['steps']-base,dx_suffix_mm=(pos(x[-1])-pos(start))*1000,
        complete_from_original=strip(a),registered=strict,unknown=e[-1]['unknown'],
        calls=calls[1:],effects=[r['result'].get('reason') for r in es if r['kind']=='effect'],
        answer=[x['text'][:150] for x in es if x['kind']=='answer'])

def strip(a):return {k:v for k,v in a.items() if k!='verified'}
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    for t in sys.argv[1:]:print(json.dumps(check(t),allow_nan=False))

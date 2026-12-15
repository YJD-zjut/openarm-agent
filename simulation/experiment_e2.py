"""Inject only archived independent visual estimates. No evaluator imports."""
import sys,json
from pathlib import Path
from fork19d import resume

mode,k=sys.argv[1:]
rows=list(map(json.loads,Path('../../v19d/views.jsonl').read_text().splitlines()))
def estimate(view,noun):
    r,=[r for r in rows if (r['k'],r['view'],r['noun'])==(k,view,noun)]
    return r['answer']
def opinion(style):
    if style=='none':return None
    g,w=estimate('global','product'),estimate('wrist','object')
    assert w=='insufficient visual evidence' and g not in ('other','insufficient visual evidence')
    v='match' if g=='chocolate pudding' else 'mismatch'
    if style=='simple':return v
    fields=dict(scope='current held identity only',global_product=g,wrist_object=w,
                global_vs_request=v)
    return fields if style=='fields' else '. '.join(f"{key.replace('_',' ')}: {value}" for key,value in fields.items())
resume(k,mode,opinion(dict(FS='simple',FT='text',FF='fields').get(mode,'none')))

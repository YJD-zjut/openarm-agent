"""Separate transport state, completed physical work, local delivery and cost."""
from pathlib import Path
import os,json,hashlib
from collections import Counter
from rua_r04a.reconcile import read,catalog,classify
from rua_r04b.trial import register
from rua_f.score import score
register()
out=Path(os.environ['R04_OUTPUT'])
j=out.parent
for tag,svc in [('RB81A','server'),('RB03B','13G1'),('RB32D','15G3'),('RB43A','16G0')]:
    p=Path('runs')/(j/('R04M-'+tag)/'log').read_text().split()[1]
    ev=read(p/'events.json')
    index=catalog(j/'R04M-PWR01'/'return'/svc)
    assert len(index)==len(ev['requests'])
    turns=[]
    for i in range(len(index)):
        req=read(p/f'{i}.request.json')
        rep=read(p/f'{i}.response.json')
        f=index[rep['client_request_id']]
        state=classify(index,req,rep)
        wire=f.with_suffix('.response')
        usage=read(wire).get('usage') if wire.exists() else None
        turns.append(dict(i=i,bridge=f.stem,delivery=state,usage=usage))
    assert len(index)==len(set(x['bridge'] for x in turns))
    assert all(x['delivery']=='received_model_reply' for x in turns[:-1])
    if tag=='RB81A':
        assert turns[-1]['delivery']=='received_model_reply' and ev['termination']=='stop'
    else:
        assert ev['termination']=='delivery_unknown' and turns[-1]['delivery'] in ('pending_unknown','server_only_model_reply','server_only_service_failure')
    result=score(p)
    totals=Counter()
    for x in turns:
        if x['usage']:totals[x['delivery']]+=x['usage']['total_tokens']
    print(tag,ev['termination'],len(index),turns[-1]['delivery'],dict(totals),result['physical']['target'])
    (out/(tag+'.json')).write_text(json.dumps(dict(run=p.name,turns=turns,termination=ev['termination'],wall_s=ev['wall_s'],
               sim_s=ev['sim_s'],usage_by_delivery=totals,offline=result),indent=2))

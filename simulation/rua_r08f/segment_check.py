"""F04 local replay of template/tokenize only. Never request a completion."""
from collections import Counter
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

import harness01.context as provider
from r01_v2_count import count, token_batch, usage
from rua_r06.reconcile import lines,check

TRIALS = (('S015',1),('S015',13),('SF008',16),('SF014',17),('SF024',1),('SF024',12))


def replay(wire, expected, response, enabled):
    cost=Counter()
    send=provider.post
    def counted(path, data):
        check(path in ('/tokenize','/apply-template'),'not read-only')
        cost['segments' if 'parse_special' in data else path]+=1
        return send(path,data)
    stats={}
    with patch.object(provider,'post',counted):
        t=perf_counter_ns()
        with token_batch() if enabled else nullcontext() as batch:
            # Same ordered messages+tools. One budget preview plus actual
            # admitted wire. Does not reconstruct the full context search.
            n=count(dict(wire,max_tokens=4096))
            check(n==count(wire,stats,output_limit=wire['max_tokens'],adaptive=True,engine_window=True),
                  'preview changed template')
        duration=perf_counter_ns()-t
    check(all(expected[k]==stats[k] for k in ('segments','template','images','flat','expected')),
          'stored segment bounds, audit or template changed')
    usage(n,response,output_limit=wire['max_tokens'])
    if batch:check(batch['segment_posts']==cost['segments'],'call accounting')
    return dict(reuse=enabled,ms=duration/1e6,posts=cost,seen=batch)


def main():
    rows=[]
    for tag,t in TRIALS:
        parent=Path(Path('runs/r08-jobs/R08'+tag,'log').read_text().splitlines()[0])
        events=lines(next(parent.glob('?'*32+'.jsonl')))
        rec,=[x for x in events if x['kind']=='preflight' and x['turn']==t]
        charge,=[x for x in events if x['kind']=='charge' and x['turn']==t]
        raw=(parent/f'{t}.wire').read_bytes()
        check(sha256(raw).hexdigest()==rec['wire'],'request hash')
        wire=json.loads(raw)
        response=json.loads((parent/f'{t}.response').read_bytes())
        check(charge['spent']==rec['spent']+response['usage']['total_tokens'],'sealed usage')
        pairs=[replay(wire,rec,response,x) for x in (False,True,True,False)]
        check(len({(x['posts']['/apply-template'],x['posts']['/tokenize']) for x in pairs})==1,
              'flat or renderer checks changed')
        rows.append(dict(tag=tag,turn=t,run=parent.name,wire=rec['wire'],template=rec['template'],
                         prompt=rec['expected'],images=rec['images'],samples=pairs))
    def sums(variant):
        tab=[s for r in rows for s in r['samples'] if s['reuse']==variant]
        return dict(pairs=len(tab),ms=sum(a['ms'] for a in tab),
                    calls=sum((a['posts'] for a in tab),Counter()))
    print(json.dumps(dict(rows=rows,original=sums(False),candidate=sums(True),
        scope='Local Basalt tokenizer and template only. Fixed admitted messages at two output limits, ABBA. No inference, no control, no context truncation.'),indent=1))


if __name__=='__main__':main()

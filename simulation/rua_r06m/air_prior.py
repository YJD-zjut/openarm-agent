"""Retrospective opportunity census, not a replay or a counterfactual motion."""
from .contrast14 import load,OUT,SRC
import json,ast,math
from hashlib import sha256

code=(SRC/'a0b73f04_air_window.py').read_bytes()
assert sha256(code).hexdigest()=='9279a8dde73c8fc1efdcca7bfe975df021423433639e1e91ee0f5e0ac2f34c7a'
fn,=[f for f in ast.parse(code).body if isinstance(f,ast.FunctionDef) and f.name=='opportunities']
namespace={}
exec(compile(ast.Module(body=[fn],type_ignores=[]),'scientist-opportunities','exec'),namespace)

def review(i):
    c=load('R06S%03d'%i)
    ops=c['ops']
    windows=list(namespace['opportunities'](ops,c['log']))
    index={op['receipt']['execution']:op for op in ops}
    candidates=[]
    for prev,op in zip(ops,ops[1:]):
        if op['action']!='carry' or sorted(set(op['cmd'])-{'watch_pixel'})!=['quat','xyz']:continue
        pk=prev['receipt']['execution']
        key=op['receipt']['execution']
        last,=[p for p in c['points'] if p['key'][0]==pk and p['terminal']]
        pts=[p for p in c['points'] if p['key'][0]==key]
        linked=[]
        for id in ('19','21'):
            def free(p):
                return 1 not in p['objects'][id]['links'] and {g>=16 for g,b,ok in p['fingers'] if ok and b==int(id)}=={False,True}
            def xyz(p):return p['objects'][id]['xyz']
            if not free(last):continue
            linked.append(dict(body=id,delta_m=[b-a for a,b in zip(xyz(last),xyz(pts[-1]))],
                bilateral_free_samples=sum(map(free,pts)),samples=len(pts)))
        candidates.append(dict(key=key,prev=pk,bilateral_at_prior_terminal=linked,
               match=any(k['execution']==key for k in windows)))
    for w in windows:
        start,end=w['start'],w['end']
        assert index[w['execution']]['start']==start and index[w['execution']]['end']==end
        assert start==index[w['prior']]['end']
        w['strictly_later_periodic_slots']=[n for n in range(start+2,end+1) if n%5==0]
        w['later_controls']=max(0,end-start-1)
    print(i,len(candidates),len(windows),[(a['key'][-4:],a['match'],[(r['body'],[round(z*1000,1) for z in r['delta_m']]) for r in a['bilateral_at_prior_terminal']]) for a in candidates],flush=True)
    return dict(n=i,run=c['run'],integrity=c['integrity'],receipt_windows=windows,direct_carry=candidates)

results=[]
for i in range(14,24):
    results.append(review(i))
    (OUT/'result.json').write_text(json.dumps(results,indent=2))

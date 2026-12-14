"""Offline screening only. No policy access. Keep all outcomes, hold out paired layouts."""
import json,sys,hashlib
from pathlib import Path
from collections import Counter
root=Path(sys.argv[1])
def read(p):return json.loads(p.read_text())
def digest(b):return hashlib.sha256(b).hexdigest()
rows=[];initial={};labels=[]
for d in map(json.loads,(root/'audit.jsonl').read_text().splitlines()):
    k=d['key'];p=Path('runs')/d['run'];g=d['group'][:2]
    target={'C':'cream_cheese_1','J':'orange_juice_1','P':'chocolate_pudding_1'}[k[0]]
    trace=(p/'evaluation/trace.jsonl').read_bytes()
    state=digest(json.dumps([json.loads(x)['state'] for x in trace.splitlines()[:10]]).encode())
    assert initial.setdefault(k,state)==state
    e=read(p/'events.json')
    assert d['forced']==0 and d['steps']<=230 and d['attempts']<=14
    auto=Counter(key for c in e['calls'] for key in ('fresh_snapshot','preview') if key in c['result'])
    good=False;first=None
    for m in d['motion']:
        i=m['request']
        if m['name']=='execute_grasp_attempt':
            good=m['raised']==[target] and m['status']=='motion_completed'
            label='target_lift' if good else 'wrong_lift' if m['raised'] and target not in m['raised'] else 'unresolved'
            if good and first is None:first=i+1
        else:
            label='placed' if good and d['official'] and m==d['motion'][-1] and m['status']=='motion_completed' else 'unverified_place'
        req=p/f'{i}.request.json';resp=p/f'{i}.response.json'
        calls=read(resp)['choices'][0]['message'].get('tool_calls',[])
        eligible=len(calls)==1 and calls[0]['function']['name']==m['name'] and label in ('placed','target_lift')
        labels.append(dict(group=g,layout=k,run=p.name,turn=i+1,label=label,review_candidate=eligible,
            train=False,split='paired_holdout' if k!='J' else 'development',task=d['official'],trace=digest(trace),
            request=digest(req.read_bytes()),response=digest(resp.read_bytes()),step=m['step']))
    rows.append(dict(g=g,k=k,success=d['official'],lift=first,steps=d['steps'],calls=d['calls'],auto=dict(auto),termination=d['termination'],
        requests=d['attempts'],tokens=d['tokens'],model_s=d['model_s'],wall_s=d['wall_s'],tool_s=d['tool_s'],initial=state,run=p.name))
    print(g,k,int(d['official']),first,d['attempts'],d['tokens'],d['steps'],d['termination'],dict(auto),[v['reason'] for v in d['motion']],str(d['final'])[-65:])
for g in ['IB','II','IE','IV']:
    a=[x for x in rows if x['g']==g and x['k']!='J']
    print(g,len(a),*[round(sum(x[q] for x in a),2) for q in ['success','requests','tokens','steps','calls','model_s','tool_s','wall_s']])
print(Counter(x['label'] for x in labels),sum(x['review_candidate'] for x in labels))
for name,items in [('results',rows),('screen',labels)]:
    (root/(name+'.jsonl')).write_text(''.join(json.dumps(x)+'\n' for x in items))

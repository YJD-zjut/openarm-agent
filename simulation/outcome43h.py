"""Offline re-evaluation. Historical scores stay immutable."""
from pathlib import Path as P
import hashlib,json,numpy as np
from collections import Counter,defaultdict
root=P('../../h43');out=root/'release'
def read(p):return json.loads(p.read_bytes())
def rows(p):return [json.loads(l) for l in open(p)]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
loc=defaultdict(list)
for x in rows('../../audit43/release/inventory.jsonl'):
 if x.get('events_sha') and x.get('trace_sha'):loc[x['run'],x['trace_sha']].append(x)
def audit(v,d):
 t=rows(d/'evaluation/trace.jsonl');e=read(d/'events.json')
 calls=[c for c in e['calls'] if c['tool'] in ('execute_grasp_attempt','place_on_support') and 'after' in c['result']]
 obs={y['step']:y for y in v['track']}
 assert len(calls)==len(v['actions']) and len(t)==v['steps']
 assert list(obs)==list(range(10,len(t)+1))
 assert all(t[i-1]['step']==i and t[i-1]['success']==o['official'] for i,o in obs.items())
 assert v['official']==t[-1]['success']
 base=dict(key=v['key'],run=d.name,mode=v['mode'],trace=v['trace_sha'],steps=len(t),initial=any(z['success'] for z in t[:10]),ever=any(z['success'] for z in t[10:]),end=t[-1]['success'],term=e.get('termination'),summary=[],events=digest(d/'events.json'))
 if v['mode']=='YA' and v['key'] in [b+str(i) for b in 'KB' for i in range(41,45)]:
    a=read(out/(v['key']+'.json'))
    assert len(a)==len(t) and all(z['pred']==z['saved']==t[z['i']-1]['success'] for z in a)
    for z in a[9:]:
        y=obs[z['i']]
        assert abs(z['lift']-y['lift'])<.000501 and abs(z['up']-y['other_up'])<1e-5 and np.allclose(z['xyz'],y['xyz'],rtol=0,atol=1e-8)
        assert z['other']==y['other']
    j=next(x for x in rows('../../d41/release/join.jsonl') if x['run']==d.name)
    base.update(answer=j['answer'],saved_strict=j['strict'])
 def score(w=5,side="",lift=50,up=10,drift=3,clear=80,record=False):
    held=False;strict=False;prior=10;holds=0
    for c,orig in zip(calls,v['actions']):
        r=c['result'];a=r['before']['steps'];b=r['after']['steps'];complete=r['status']=='motion_completed'
        assert c['tool']==orig['tool'] and b==orig['steps'] and prior<=a<=b<=len(t) and complete==orig['completed']
        prior=b;strict=False
        width=w if not side or side==c["tool"] else 5
        if b-a<width and width!=5:return None
        last=[obs[i] for i in range(b-width+1,b+1)]
        rec=dict(a=a,b=b,span=b-a,tool=c['tool'],done=complete,reason=r.get('reason'))
        if c['tool']=='execute_grasp_attempt':
            good=complete and all(y['jaw'] and y['lift']>lift and 'floor' not in y['other'] for y in last)
            peak=max(obs[i]['other_up'] for i in range(10,b+1))
            local=max(obs[i]['other_up'] for i in range(a,b+1))
            held=good and peak<up;holds+=int(held)
            if record:
                assert held==orig['eligible_lift']
                prior10=[obs[i] for i in range(b-9,b+1)] if b-a>=10 else []
                rec.update(min10=min((z["lift"] for z in prior10),default=None),jaw10=sum(z["jaw"] for z in prior10),floor10=sum("floor" in z["other"] for z in prior10),held=held,local=good and local<up,peak=peak,localmax=local,minlift=min(y['lift'] for y in last))
        else:
            spread=max(np.linalg.norm(np.ptp([x['xyz'] for x in last],axis=0).reshape(2,3),axis=1))*1000
            gap=(r['after']['position_world_m'][2]-last[-1]['xyz'][2])*1000
            release=next((i for i,q in enumerate(t[a:b]) if q['u'][-1]<0),None)
            gates=dict(prior_lift=held,completed=complete,stable=spread<drift,opened=release is not None,vertical=gap>clear,opening=r['after']['opening_m']>.07,contact=all(z['basket'] for z in last),free=all(not z['jaw'] for z in last),predicate=all(z['official'] for z in last))
            strict=all(gates.values())
            if record:
                assert strict==orig['placed'] and release==orig['open_index']
                rec.update(early_contact=any(obs[i]['official'] and obs[i]['jaw'] for i in range(a+1,a+1+release)) if release is not None else None,open_final=r["after"]["opening_m"],first_open_step=a+1+release if release is not None else None,placed=strict,failed=[k for k,h in gates.items() if not h],spread=spread,gap=gap,release=release,first=next((i for i in range(a+1,b+1) if obs[i]['official']),None),max_up=max(obs[i]['other_up'] for i in range(10,b+1)))
        if record:base['summary'].append(rec)
    return [holds,strict]
 base['original']=score(record=True)
 if 'saved_strict' in base:assert base['original'][1]==base['saved_strict']
 base['variants']={k+str(n):score(**{k:n}) for k,vs in dict(w=[3,10],lift=[40,60],up=[5,20],drift=[1,5],clear=[60,100]).items() for n in vs}
 for tool in ['execute_grasp_attempt','place_on_support']:
    base['variants'][tool]=score(10,side=tool)
 base['variants']['strict_all_up']=[base['original'][0],base['original'][1] and max(z['other_up'] for z in obs.values())<10]
 return base
allrows=[];excluded=[];seen=set();files=sorted(set(root.joinpath('mfiles').read_text().splitlines()))
for file in files:
 for line in open(file):
    if not line.startswith('MROW '):continue
    v=json.loads(line[5:]);k=v['run'],v['trace_sha']
    if k in seen:continue
    seen.add(k)
    candidates=loc[k]
    for x in candidates:
        d=P('../../..')/x['path']
        if digest(d/'events.json')==x['events_sha'] and digest(d/'evaluation/trace.jsonl')==v['trace_sha']:break
    else:
        excluded.append([file,*k,'no matching event+trace']);continue
    try:r=audit(v,d)
    except Exception as err:
        import traceback
        excluded.append([file,*k,str(err),traceback.extract_tb(err.__traceback__)[-1].lineno]);continue
    r.update(source=file);allrows.append(r)
(out/'excluded.json').write_text(json.dumps(excluded))
(out/'matched.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in allrows))
print('seen',len(seen),'matched',len(allrows),'excl',Counter(v[-1] for v in excluded))
for sample in [[x for x in allrows if 'answer' in x],allrows]:
 u={v['trace']:v for v in sample}
 print('unique',len(u),'init',sum(v['initial'] for v in u.values()),'ever/end/strict',Counter((v['ever'],v['end'],v['original'][1]) for v in u.values()))
 print('gates',Counter(tuple(x['summary'][-1].get('failed',['no_place'])) if x['summary'] else () for x in u.values() if x['end'] and not x['original'][1]))
 for k in next(iter(u.values()))['variants']:
    print(k,Counter(None if x['variants'][k] is None else tuple(int(a)-int(b) for a,b in zip(x['variants'][k],x['original'])) for x in u.values()))
 print('short',sum(q['span']<5 for x in u.values() for q in x['summary']),'local',sum(q.get('local',False) and not q['held'] for x in u.values() for q in x['summary']))
a=[x for x in u.values() if x['original'][1]]
print('before/open/end',sum(x['summary'][-1]['first']<x['summary'][-1]['first_open_step'] for x in a),sum(x['summary'][-1]['first']==x['summary'][-1]['first_open_step'] for x in a),sum(x['summary'][-1]['early_contact'] for x in a))
print('10 step all original strict, lift <=50, jaw full, floor',Counter((x['summary'][-2]['min10']<=50,x['summary'][-2]['jaw10']==10,x['summary'][-2]['floor10']>0) for x in a))
print('budget',Counter(x['summary'][-1]['reason'] for x in u.values() if x['end'] and not x['original'][1]))
print('D041',sum(v['steps'] for v in allrows if 'answer' in v),[(v['key'],v['end'],bool(v['answer'])) for v in allrows if 'answer' in v])
print('conflicting original scores',sum(len({str(y['original']) for y in allrows if y['trace']==v})>1 for v in u))

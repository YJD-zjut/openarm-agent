"""D043-F. No network, model or sim. Historical rates use unique event digests."""
from pathlib import Path as P
from collections import Counter
from unittest.mock import patch
from tempfile import TemporaryDirectory
import json,hashlib,contextlib,io
import study
from harness01 import context
out=P('../../f43/release')
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def lines(p):return list(map(json.loads,p.read_text().splitlines())) if p.exists() else []
def test():
 with TemporaryDirectory() as td:
    d=P(td)
    sends=[]
    for n,delta in [(28671,0),(28672,0),(28673,0),(28672,1)]:
        def send(w):
            sends.append(n)
            return dict(usage=dict(prompt_tokens=n+delta))
        with patch.object(context,'count',return_value=n):
            z=context.invoke(dict(messages=[],max_tokens=4096),d,send)
        print('stub',n,delta,z)
    assert sends==[28671,28672,28672] and z['error']=='token_count_drift'
    folder=d
    class Dummy:
        locked=False
        run=folder
        class d:time=0
        def __init__(self,cfg):pass
        def close(self):pass
    class Probe:
        sim_class=Dummy
        def setup(self):return {},[dict(function=dict(name='get_robot_state',parameters={'type':'object'}))],'test',14
        def begin(self,s,h,e):return h
        def call(self,s,n,a,e):return dict(ok=True)
    for count in (1,2):
        history=[]
        def model(data):
            history.append(sum(m['role']=='tool' for m in data['messages']))
            calls=[dict(id=f'{len(history)}-{i}',function=dict(name='get_robot_state',arguments='{}')) for i in range(count)]
            return dict(choices=[dict(message=dict(role='assistant',tool_calls=calls),finish_reason='tool_calls')])
        with contextlib.redirect_stdout(io.StringIO()):study.run('probe',experiment=Probe(),model=model)
        e=read(d/'events.json')
        assert len(e['calls'])==14*count and all(c['result']==dict(ok=True) for c in e['calls'])
        assert history==list(range(0,count*14,count)) and e['termination']=='budget'
        print('stub study.run',count,history,len(e['calls']),e['termination'])
def audit(x,p):
 e=read(p/'events.json');requests=e.get('requests',[]);n=len(requests)
 r=dict(run=p.name,events=x['events_sha'],refs=x['refs'][:1],term=e.get('termination'),trace=x.get('trace_sha'),official=x.get('official_last'),n=n)
 c=lines(p/'context.jsonl')
 if c:
    for j in c:assert sha(p/(j['wire']+'.wire'))==j['wire']
    r.update(ctx=len(c),blocked=sum(j['blocked'] for j in c),exact=sum(j.get('reported')==j['prompt'] for j in c),peak=max(j['prompt'] for j in c),preflight=sum(j['preflight_s'] for j in c))
 seen=set();rep=ok=multi=length=files=hits=0
 r.update(motion_multi=0,double=0)
 for i in range(n):
    f=p/f'{i}.response.json'
    if not f.exists():continue
    files+=1;z=read(f)
    if 'error' in z:
        err=str(z['error'])
        r.update(error='window' if 'exceeds the context window' in err else 'other',error_sha=sha(f))
    if not z.get('choices'):continue
    a=z['choices'][0];calls=a['message'].get('tool_calls') or []
    multi+=int(len(calls)>1)
    if len(calls)>1:
        m=sum(t["function"]["name"] in ("execute_grasp_attempt","place_on_support") for t in calls)
        r["motion_multi"]+=int(m>0);r["double"]+=int(m>1)
    if a.get('finish_reason')=='length':
        length+=1
        s=a['message'].get('content') or ''
        r.update(length_sha=sha(f),completion=(z.get('usage') or {}).get('completion_tokens'),repeated_text=s.count('The task is complete.'),tool_count=len(calls),model=z.get('model'))
    for t in calls:
        g=t['function']
        try:k=(g['name'],json.dumps(json.loads(g['arguments']),sort_keys=True))
        except Exception:continue
        if k in seen:
            rep+=1
            q=[v.get('result') for v in e['calls'] if v.get('i')==i and v.get('id')==t.get('id')]
            if len(q)==1 and isinstance(q[0],dict):
                ok+=int('error' not in q[0])
                hits+=int(any(w in str(q[0].get('error','')).lower() for w in ('duplicate','repeat','重复')))
        seen.add(k)
 r.update(files=files,multi=multi,rep=rep,noerror=ok,repeat_error=hits,length=length)
 return r
def evidence(data):
 cases=[]
 for k in ['J43','J51']:
    root=P('../../../a22')
    f=root/(k+'QA.audit')
    a=json.loads(f.read_text().split('MROW ')[1])
    d=root/'simulation/runs'/a['run']
    y=next(v for v in data if v['run']==a['run'])
    assert a['trace_sha']==sha(d/'evaluation/trace.jsonl')==y['trace']
    assert a['actions'][-1]['placed'] and a['official'] and y['term']=='length'
    e=read(d/'events.json');q=e['requests']
    cases.append(dict(key=k,audit=sha(f),summary={i:j for i,j in a.items() if i!='track'},seconds=q[-1]['s'],all_seconds=sum(v['s'] for v in q),all_completion=sum(v['usage']['completion_tokens'] for v in q),last_completion=q[-1]['usage']['completion_tokens'],calls=[v['tool'] for v in e['calls']]))
 (out/'placed.json').write_text(json.dumps(cases,indent=2))
 print('placed',[(r['key'],r['seconds'],r['all_seconds'],r['last_completion'],r['all_completion']) for r in cases])
 print('multi motion',sum(v['motion_multi'] for v in data),sum(v['double'] for v in data))
if __name__=='__main__':
 test()
 seen=set();data=[]
 for x in lines(P('../../audit43/release/inventory.jsonl')):
    if not x.get('events_sha') or x['events_sha'] in seen:continue
    p=P('../../..')/x['path']
    if not (p/'events.json').exists() or sha(p/'events.json')!=x['events_sha']:continue
    seen.add(x['events_sha']);data.append(audit(x,p))
 (out/'audit.jsonl').write_text(''.join(json.dumps(v)+'\n' for v in data))
 ids={read(P('runs/YA18f')/(b+str(i))/'run.json')['run'] for b in 'KB' for i in range(41,45)}
 for group in [data,[v for v in data if v.get('ctx')],[v for v in data if v['run'] in ids]]:
    print(len(group),Counter(v['term'] for v in group),{k:sum(v.get(k,0) for v in group) for k in 'n files ctx blocked exact preflight multi rep noerror repeat_error length'.split()},max(v.get('peak',0) for v in group))
 for t in ['budget','length','api_error']:
    g=[v for v in data if v['term']==t]
    print(t,Counter(v['official'] for v in g),Counter(v.get('error') for v in g),Counter(v.get('repeated_text') for v in g),len(set(v['trace'] for v in g if v['official'])))
 evidence(data)

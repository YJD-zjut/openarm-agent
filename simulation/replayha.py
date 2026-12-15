"""Reissue recorded decisions in a fresh HA process. Translate opaque IDs only."""
from liveha import casesha,task,run,sys
from harness01.live import attach
from pathlib import Path
import json
def read(p):return json.loads(p.read_text())
def bind(old,new,ids):
    if isinstance(old,dict):
        for k,v in old.items():
            if k in ('id','preview_id','snapshot_id') and isinstance(v,str):
                assert ids.setdefault(v,new[k])==new[k]
            elif isinstance(v,(dict,list)):bind(v,new[k],ids)
    elif isinstance(old,list):
        for a,b in zip(old,new,strict=True):bind(a,b,ids)

def main(k):
    root=Path('runs')
    orig=root/read(root/('QA18f' if k.startswith('J') else 'H018f')/k/'run.json')['run']
    t=task('HR',k)
    attach(t,'replay')
    ids={}
    i=0
    def model(data):
        nonlocal i
        hist=data['messages']
        if i:
            old=read(orig/f'{i}.request.json')['messages']
            assert len(old)==len(hist)
            for x,y in zip(old,hist):
                if x['role']=='tool':
                    bind(json.loads(x['content']),json.loads(y['content']),ids)
                if x['role']=='user':assert x==y
        answer=read(orig/f'{i}.response.json')
        for c in answer['choices'][0]['message'].get('tool_calls',[]):
            f=c['function']
            a=json.loads(f['arguments'])
            f['arguments']=json.dumps({n:ids.get(v,v) if isinstance(v,str) else v for n,v in a.items()})
        i+=1
        return answer
    p=run(k,model=model,experiment=t)
    assert read(p/'events.json')['termination']==read(orig/'events.json')['termination']
    for name in ['evaluation/trace.jsonl']:
        assert (p/name).read_bytes()==(orig/name).read_bytes()
    print('EXACT',k,i)
if __name__=='__main__':main(sys.argv[1])

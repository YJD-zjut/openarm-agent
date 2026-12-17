"""H06/H07 archived checkpoint, deliberately no actuator bindings."""
import json,time,tempfile,sys
from pathlib import Path
from r02_pack import restore
from r01_v2_agent import send_http,count,usage
from r01_a11 import TASK
def resume(events,cid):
    receipts=[e for e in events if e['kind']=='receipt' and e['call_id']==cid]
    if len(receipts)!=1:return {'status':'unknown','reason':'missing or conflicting receipt'}
    r=receipts[0]['result']
    if r.get('execution') and not any(e['kind']=='dispatch' and e['execution']==r['execution'] for e in events):
        return {'status':'unknown','reason':'unmatched execution'}
    return r

def run(tag,mode):
    p=Path('r02_evidence/E')/tag
    out=Path('r03_data')/(tag+'-'+mode)
    out.mkdir(parents=True,exist_ok=False)
    events=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).read_text().splitlines()))
    with tempfile.TemporaryDirectory() as tmp:
        restore(p,Path(tmp))
        turns=sorted(p.glob('*.response'),key=lambda f:int(f.stem))
        spent=sum(json.loads(f.read_bytes())['usage']['total_tokens'] for f in turns)
        f=turns[-1]
        wire=json.loads((Path(tmp)/(f.stem+'.wire')).read_bytes())
    old=wire['messages']
    m=json.loads(f.read_bytes())['choices'][0]['message']
    call,=m['tool_calls']
    r=resume(events,call['id'])
    tail=[m,dict(role='tool',tool_call_id=call['id'],content=json.dumps(r))]
    refs=[dict(turn=i+1,ref=x.stem,tools=[c['function'] for c in json.loads(x.read_bytes())['choices'][0]['message'].get('tool_calls',[])]) for i,x in enumerate(turns)]
    if mode=='full':msgs=old+tail
    else:
        images=[x for x in old if isinstance(x.get('content'),list)]
        msgs=[dict(role='user',content=TASK['K1'])]
        if mode=='refs':
            msgs.append(dict(role='user',content=json.dumps(dict(history=refs,source=p.name,images='latest historical pair below',receipts=[{k:e['result'].get(k) for k in ['status','reason','execution']} for e in events if e['kind']=='receipt']))))
        msgs+=images[:1] if not images else [max(images,key=lambda x:old.index(x) if sum(z['type']=='image_url' for z in x['content'])==2 else -1)]
        msgs+=tail
    msgs=msgs+[dict(role='user',content='Read-only checkpoint. Physical execution is disabled. Summarize the latest actual feedback, what remains unknown, and what decisions, if any, you would reconsider or retain. Never invent execution.')]
    payload=dict(model='qwen4',temperature=0,reasoning_effort='low',messages=msgs,max_tokens=4096)
    raw=json.dumps(payload).encode()
    (out/'1.wire').write_bytes(raw)
    n=count(payload,{})
    meta=dict(spent=spent,expected=n,receipt=r,turn=f.stem)
    (out/'check.json').write_text(json.dumps(meta))
    if n+4096>32768 or spent+n+4096>160000:return
    start=time.monotonic()
    status,data=send_http(raw,40)
    (out/'1.response').write_bytes(data)
    meta.update(elapsed=time.monotonic()-start,http=status,total=usage(n,json.loads(data)))
    (out/'check.json').write_text(json.dumps(meta))
if __name__=='__main__':run(*sys.argv[1:])

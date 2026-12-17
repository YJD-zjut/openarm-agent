"""Historical reconstruction only. No actuator or new physics."""
from r03b_batch import parse
from r02_pack import restore
from r01_v2_agent import send_http,count,usage
from pathlib import Path
from tempfile import TemporaryDirectory
import json,copy,time

def make():
    root=Path('r03b_data/raw4102')
    with TemporaryDirectory() as d:
        restore(root,Path(d))
        wire=json.loads(Path(d,'7.wire').read_bytes())
        initial=json.loads(Path(d,'1.wire').read_bytes())['messages'][2]
    choice=json.loads((root/'7.response').read_bytes())['choices'][0]
    a,b=parse(choice,None,spatial=True)
    assert (a[1:],b[1:])==(('last_receipt',{}),('past_view',{'index':2}))
    msgs=wire['messages']
    evidence=json.loads(msgs[-1]['content'])
    assert evidence['receipt']['status']=='interrupted'
    view=initial
    assert view['role']=='user' and len(view['content'])==5
    msgs.append({k:v for k,v in choice['message'].items() if k!='reasoning_content'})
    for item,result in [(a,dict(status='read',historical=True,record=evidence)),(b,dict(status='read',historical=True,index=2))]:
        msgs.append(dict(role='tool',tool_call_id=item[0],content=json.dumps(result)))
    msgs.append(view)
    return wire

def ask(label):
    w=make()
    view=w['messages'][-1]['content'][0]
    v=json.loads(view['text'])
    view['text']=('Historical only. ' if label=='original' else
                  f"Historical only, captured at step {v['body']['steps']}, before execution. Do not assign its pose to a later step. ")+view['text']
    p=Path('/tmp/r03b')/('B05-'+label)
    p.mkdir()
    raw=json.dumps(w).encode()
    n=count(w,{})
    assert 0<n<=28672
    (p/'1.wire').write_bytes(raw)
    start=time.monotonic()
    status,data=send_http(raw,90)
    (p/'1.response').write_bytes(data)
    cost=usage(n,json.loads(data))
    (p/'meta.json').write_text(json.dumps(dict(status=status,elapsed=time.monotonic()-start,tokens=cost)))
if __name__=='__main__':
    for label in ['original','timed']:ask(label)

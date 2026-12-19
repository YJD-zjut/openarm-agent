"""Historical GS01 replacement read. No execution; forced calls are test inputs."""
import base64,hashlib,json,sys
from pathlib import Path
from r03g2_test import fake
from r01_a11 import PROMPT
from r01_v2_agent import send_http,usage,compact,count,sha
from r03f_evidence import root
from r03b_batch import paired

def reconstruct(d):
    hashes=json.loads((root/'GS01/files.json').read_bytes())
    indices=[]
    messages=[]
    for i in range(1,44):
        raw=(d/f'{i}.wire').read_bytes()
        assert sha(raw)==hashes[f'{i}.wire']
        m=json.loads(raw)['messages']
        messages.extend(m[0 if i==1 else max(j for j,t in enumerate(m) if t['role']=='assistant'):])
    for i in (117,118):
        tile=paired(messages,i)
        assert tile==messages[i+2]
        blob=base64.b64decode(tile['content'][-1]['image_url']['url'].split(',')[1])
        indices.append(dict(index=i,receipt=messages[i]['tool_call_id'],png=sha(blob)))
    return messages,indices

def prepare():
    d=Path('runs')/json.loads((root/'GS01.json').read_bytes())['id']
    h,indices=reconstruct(d)
    s=fake()
    s.history=h
    s.current=lambda:dict(id='historical')
    s.unknown=False
    s.diagnostic=None
    calls=[dict(type='function',id=f'probe{i}',function=dict(name='recall',arguments=json.dumps(dict(index=i)))) for i in (117,118)]
    batch=s.parse_calls(dict(finish_reason='tool_calls',message=dict(role='assistant',tool_calls=calls)),{},spatial=True)
    answers=[]
    images=[]
    for cid,k,a in batch:
        r=s.actor(cid,k,a)
        assert r['status']=='read'
        answers.append(dict(role='tool',tool_call_id=cid,content=json.dumps(r)))
        images.append(s.extra)
        s.extra=None
    h[0]=dict(role='system',content=PROMPT)
    h[1]=dict(role='user',content='Review the two requested historical tiles. Report their record indices. No actions.')
    h.extend([dict(role='assistant',content=None,tool_calls=calls),*answers,*images])
    payload=dict(model='qwen4',temperature=0,reasoning_effort='low',max_tokens=4096,messages=h,tools=s.model_tools)
    w=compact(s.prepare_context(payload,39999))
    assert w==compact(s.prepare_context(payload,40000))
    for a,m in zip(indices,w['messages'][-2:]):
        assert a['receipt'] in str(m) and sha(base64.b64decode(m['content'][-1]['image_url']['url'].split(',')[1]))==a['png']
    return w,indices

if __name__=='__main__':
    w,ids=prepare()
    n=count(w)
    print(n,ids,flush=True)
    if sys.argv[1:]==['--send']:
        d=root/'G2R01'
        d.mkdir()
        raw=json.dumps(w).encode()
        (d/'recall.wire').write_bytes(raw)
        status,b=send_http(raw,75)
        (d/'recall.response').write_bytes(b)
        out=json.loads(b)
        assert status==200
        report=dict(wire=sha(raw),response=sha(b),tokens=usage(n,out),records=ids)
        (d/'audit.json').write_text(json.dumps(report,indent=2))
        print(report)

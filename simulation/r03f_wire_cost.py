"""Lossless formatting control. Do not change strings, numeric values or arrays."""
import json,sys,tempfile,hashlib
from pathlib import Path
from r02_pack import restore
from r01_a11 import count
from r03f_evidence import events,root

def dense(w):
    ms=w['messages']
    if len(ms)<3:return w
    m=ms[2]
    text=m.get('content')
    if m['role']!='user' or not isinstance(text,str) or not text.startswith('Historical references '):return w
    head,mark,tail=text.partition('record. ')
    if not mark:raise ValueError('history header')
    data,end=json.JSONDecoder().raw_decode(tail)
    if not isinstance(data,list):raise ValueError('history')
    body=json.dumps(data,separators=(',',':'),allow_nan=False)
    if json.dumps(data,allow_nan=False)!=tail[:end]:raise ValueError('noncanonical history')
    return dict(w,messages=[*ms[:2],dict(m,content=head+mark+body+tail[end:]),*ms[3:]])

def compact_records(w):
    out=dense(w)
    msgs=[]
    for m in out['messages']:
        if m['role']=='tool':
            text=m['content']
            data=json.loads(text)
            if isinstance(data,dict) and json.dumps(data,allow_nan=False)==text:
                m=dict(m,content=json.dumps(data,separators=(',',':'),allow_nan=False))
        msgs.append(m)
    return dict(out,messages=msgs)

def check(tag,transform=compact_records):
    d=root/tag
    log=events(tag)
    checks=[e for e in log if e['kind']=='preflight']
    charges=[e for e in log if e['kind']=='charge']
    with tempfile.TemporaryDirectory() as tmp:
        restore(d,Path(tmp))
        rows=[]
        for i,e in enumerate(checks,1):
            raw=(Path(tmp)/f'{i}.wire').read_bytes()
            assert hashlib.sha256(raw).hexdigest()==e['wire'] and e['turn']==i
            w=json.loads(raw)
            v=transform(w)
            before=e['expected']
            if i<=len(charges):
                used=json.loads((d/f'{i}.response').read_bytes())['usage']
                assert before==used['prompt_tokens']
            if v!=w:
                assert count(w)==before
                after=count(v)
            else:after=before
            saved=sum(r['delta'] for r in rows)
            rows.append(dict(turn=i,before=before,after=after,delta=before-after,
              sent=i<=len(charges),spent=e['spent'],projected_reservation=e['spent']-saved+after+w['max_tokens']))
    return dict(tag=tag,delta_sent=sum(r['delta'] for r in rows if r['sent']),turns=rows)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    for t in sys.argv[2:]:print(json.dumps(check(t,{'history':dense,'both':compact_records}[sys.argv[1]])),flush=True)

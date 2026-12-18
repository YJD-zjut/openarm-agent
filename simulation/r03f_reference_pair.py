"""Local no-dispatch paired read-choice probe. No policy or actuator imports."""
import json,tempfile,sys,time
from pathlib import Path
from r02_pack import restore
from r01_v2_agent import count,usage,send_http,sha

src=Path('r03c_data/FS41')
dest=Path('r03c_data/FS43')
order=((25,False),(25,True),(22,True),(22,False))
old='Historical dual view indices: '
new='Historical dual view indices for past_view(index), not recall(index): '
def build(t,typed):
    with tempfile.TemporaryDirectory() as tmp:
        restore(src,Path(tmp))
        raw=(Path(tmp)/f'{t}.wire').read_bytes()
    w=json.loads(raw)
    assert json.dumps(w).encode()==raw
    system=w['messages'][0]['content']
    assert system.count(old)==1
    views=json.loads(system.split(old)[1])
    note=w['messages'][2]['content']
    text=[r['index'] for r in json.loads(note.partition('record. ')[2])]
    assert set(text).isdisjoint(views)
    if typed:w['messages'][0]['content']=system.replace(old,new)
    return w,views,text

def outcome(c,views,text):
    out=[]
    for item in c['message'].get('tool_calls') or []:
        fn=item['function']
        name=fn['name']
        try:args=json.loads(fn['arguments'])
        except (TypeError,ValueError):args=None
        row=dict(name=name)
        if name in ('past_view','recall'):
            i=args.get('index') if isinstance(args,dict) else None
            row.update(index=i,listed=type(i)==int and set(args)=={'index'} and
                       i in (views if name=='past_view' else text))
        out.append(row)
    return out

def run():
    dest.mkdir()
    for t,a in order:
        w,v,txt=build(t,a)
        raw=json.dumps(w).encode()
        p=dest/(str(t)+('-typed' if a else '-base'))
        p.mkdir()
        meta={'t':t,'typed':a,'sha256':sha(raw),'dispatched':False}
        n=count(w,meta)
        assert 0<n<=32768-4096
        (p/'input.json').write_text(json.dumps(meta))
        start=time.monotonic()
        status,data=send_http(raw,150)
        (p/'raw.response').write_bytes(data)
        out=json.loads(data)
        assert status==200 and out['model']=='qwen4'
        result=dict(tokens=usage(n,out),seconds=time.monotonic()-start,response=sha(data),
                    choices=outcome(out['choices'][0],v,txt))
        (p/'result.json').write_text(json.dumps(result))
        print(t,a,result['tokens'],result['choices'],flush=True)
def check():
    for t,a in order:
        w,v,txt=build(t,a)
        p=dest/(str(t)+('-typed' if a else '-base'))
        meta=json.loads((p/'input.json').read_bytes())
        r=json.loads((p/'result.json').read_bytes())
        data=(p/'raw.response').read_bytes()
        out=json.loads(data)
        assert meta['sha256']==sha(json.dumps(w).encode()) and not meta['dispatched']
        assert sha(data)==r['response'] and usage(meta['expected'],out)==r['tokens']
        assert outcome(out['choices'][0],v,txt)==r['choices']
        print(t,a,r['tokens'],r['choices'])
if __name__=='__main__':
    if not __debug__:raise RuntimeError('checks required')
    {'run':run,'check':check}[sys.argv[1]]()

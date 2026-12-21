"""Q13 matched terminal inputs. No action dispatch or simulator instance."""
import json,sys,time,hashlib,http.client
from pathlib import Path
from rua_r04a.panda_files import archive
from r01_v2_count import count
from r04b_window import room,define
from r02_pack import pack

ORDER=[(151,'original'),(152,'defined'),(152,'original'),(151,'defined'),
       (152,'room'),(151,'room'),(151,'both'),(152,'both')]

def build(tag,mode):
    files,n,wire,_=archive(Path('r03c_data')/f'R04S{tag}')
    w=wire(n)
    assert hashlib.sha256(json.dumps(w).encode()).hexdigest()==files[f'{n}.wire']
    if mode in ('defined','both'):w=define(w)
    size=count(w)
    if mode in ('room','both'):w=dict(w,max_tokens=room(size))
    return w,size

def run(tag,mode,path):
    w,n=build(tag,mode)
    raw=json.dumps(w).encode()
    path.with_suffix('.wire').write_bytes(raw)
    c=http.client.HTTPConnection('127.0.0.1',11439,timeout=None)
    start=time.monotonic()
    try:
        c.request('POST','/v1/chat/completions',raw,{'Content-Type':'application/json'})
        r=c.getresponse()
        data=r.read()
    finally:c.close()
    path.with_suffix('.response').write_bytes(data)
    dt=time.monotonic()-start
    v=json.loads(data)
    assert r.status==200 and v['model']==w['model']
    u=v['usage']
    assert n==u['prompt_tokens'] and 0<=u['completion_tokens']<=w['max_tokens']<=room(n)
    assert u['total_tokens']==n+u['completion_tokens']
    choice=v['choices'][0]
    row=dict(source=tag,mode=mode,seconds=dt,usage=u,cap=w['max_tokens'],finish=choice['finish_reason'],
             calls=[c['function']['name'] for c in choice['message'].get('tool_calls') or []])
    path.with_suffix('.json').write_text(json.dumps(row))
    print(row,flush=True)

if __name__=='__main__':
    if not __debug__ or sys.argv[1:]!=['R04B201']:raise ValueError('frozen read-only series')
    dest=Path('runs/R04B201')
    dest.mkdir(exist_ok=False)
    try:
        for i,(t,m) in enumerate(ORDER,1):run(t,m,dest/str(i))
    finally:pack(dest,Path('r03c_data/R04B201'))

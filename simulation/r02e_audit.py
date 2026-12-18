"""Offline only, full denominator including aborted calls and reset steps."""
import json,sys,gzip,hashlib,math
from pathlib import Path
from r02_pack import pack,restore

def rows(p):
    if p.exists():
        with p.open() as fp:
            for line in fp:yield json.loads(line)

def inspect(p,*,errors=None):
    ev=p/'evaluation'
    a=list(rows(p/'control/audit.jsonl'))
    wires=sorted(p.glob('*.wire'),key=lambda x:int(x.stem))
    actions=[]
    for f in sorted(p.glob('*.response'),key=lambda x:int(x.stem)):
        d=json.loads(f.read_bytes())
        if errors is not None and d.get('error'):
            errors.append(dict(turn=f.stem,error=d['error'],usage=d.get('usage')))
            continue
        m=d['choices'][0]['message']
        actions.append(dict(turn=f.stem,tokens=d['usage']['total_tokens'],calls=[x['function'] for x in m.get('tool_calls',[])],answer=m.get('content') if not m.get('tool_calls') else None,ms=sum(d.get('timings',{}).get(k,0) for k in ['prompt_ms','predicted_ms'])))
    first=None
    mismatch=0
    terminals=0
    initial=None
    last=None
    for x,y in zip(rows(ev/'a11.jsonl'),rows(ev/'pairs.jsonl'),strict=True):
        assert [x['key'],x['index'],x['terminal']]==y[:3]
        if x['terminal']:
            terminals+=1
            mismatch+=abs(x['time']-y[3])>1e-9
        if not initial and x['terminal']:initial=x
        hits=[r[:5] for r in x['pairs'] if r[2] in (12,14,15,16,17) or r[3] in (12,14,15,16,17)]
        if hits and not first:first=dict(key=x['key'],index=x['index'],tcp=x['tcp'],hits=hits,time=x['time'])
        last=x
    seg=[]
    for r in a:
        cmd=r.get('cmd') or {}
        end=r.get('end46') or {}
        err=math.dist(cmd['xyz'],end['eef'])*1000 if 'xyz' in cmd and 'eef' in end else None
        seg.append(dict(cmd=cmd,end=r['end'],receipt=r['receipt'],mm=err,eef=end.get('eef')))
    def read(name):
        f=ev/name
        if f.exists():return json.loads(f.read_bytes())
    data=[f.stat().st_mtime for f in p.rglob('*') if f.is_file()]
    return dict(id=p.name,wires=len(wires),requests=len(actions),tokens=sum(x['tokens'] for x in actions),infer_ms=sum(x['ms'] for x in actions),file_span_s=max(data)-min(data),steps=sum(1 for _ in rows(ev/'trace.jsonl')),commands=seg,first=first,actions=actions,terminals=terminals,clock_errors=int(mismatch),target_start=initial['objects']['19']['xyz'] if initial else None,target_end=last['objects']['19']['xyz'] if last else None,t0=read('t0.json'),verdict=(read('extension.json') or {}).get('verdict'),first_wire=hashlib.sha256(wires[0].read_bytes()).hexdigest() if wires else None)

def archive(p,out):
    pack(p,out)
    for key in ['a11','pairs','boundary']:
        f=p/'evaluation'/(key+'.jsonl')
        if f.exists():
            blob=gzip.compress(f.read_bytes(),compresslevel=3,mtime=0)
            (out/(key+'.jsonl.gz')).write_bytes(blob)
    verify(out)

def verify(out):
    restore(out,None)
    for k,v in json.loads((out/'files.json').read_bytes()).items():
        if k.endswith(('.json','.response','.jsonl')):
            f=out/k
            raw=f.read_bytes() if f.exists() else gzip.decompress((out/(f.name+'.gz')).read_bytes())
            assert hashlib.sha256(raw).hexdigest()==v

if __name__=='__main__':
    for f in map(Path,sys.argv[1:]):
        p=Path(next(x for x in f.read_text().splitlines() if x.startswith('/home/')))
        x=inspect(p)
        print(f.name,x['steps'],x['verdict'],x['clock_errors'],x['terminals'],(x['first'] or {}).get('hits',[None])[0],[(c['cmd'].get('xyz'),c['receipt']['first']) for c in x['commands'] if 'xyz' in c['cmd'] or c['receipt']['first']])

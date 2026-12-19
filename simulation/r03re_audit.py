"""Offline receipt/trace audit. Run from simulation with assertions enabled."""
import gzip,json,hashlib,sys
from pathlib import Path
from r02_pack import restore
root=Path('r03c_data')
def sha(b):return hashlib.sha256(b).hexdigest()
def lines(b):return list(map(json.loads,b.splitlines()))

def save(tag,path):
    dst=root/tag
    dst.mkdir(exist_ok=False)
    files={}
    for p in sorted(path.rglob('*')):
        if not p.is_file():continue
        name=p.relative_to(path).as_posix()
        data=p.read_bytes()
        files[name]=[len(data),sha(data)]
        if name in ('config.json','re_window.json','io.jsonl','control/audit.jsonl','evaluation/trace.jsonl','source.jsonl') or len(p.stem)==32 and p.suffix=='.jsonl':
            (dst/(name.replace('/','-')+'.gz')).write_bytes(gzip.compress(data,mtime=0))
    (dst/'index.json').write_text(json.dumps(dict(run=path.name,files=files),indent=2))

def audit(tag):
    dst=root/tag
    index=json.loads((dst/'index.json').read_bytes())
    def read(k):
        b=gzip.decompress((dst/(k.replace('/','-')+'.gz')).read_bytes())
        assert [len(b),sha(b)]==index['files'][k]
        return b
    for p in dst.glob('*.gz'):read(p.stem.replace('-','/'))
    meta=json.loads(read('re_window.json'))
    assert meta['open_steps']==meta['ignore_done']==(tag=='RE02')
    trace=read('evaluation/trace.jsonl')
    a=lines(read('control/audit.jsonl'))
    prev=0
    for row in a:
        assert row['start']==prev and row['scans']==25*(row['end']-prev)
        assert not any(row[k] for k in ('errors','late','error','events'))
        prev=row['end']
    assert [r['step'] for r in lines(trace)]==list(range(1,prev+1))
    events=lines(read(next(k for k in index['files'] if len(k)==38 and k.endswith('.jsonl'))))
    rc={e['call_id']:e['result'] for e in events if e['kind']=='receipt'}
    io=lines(read('io.jsonl'))
    sent=[r for r in io if r.get('command')]
    assert len(sent)==len(a)-1 and not any(k.endswith('.wire') for k in index['files'])
    req=next(e['intent']['args'] for e in events if e['kind']=='decision' and e['intent']['call_id']=='advance')
    assert rc['hold265']['steps']==317
    r=rc['advance']
    report=dict(run=index['run'],raw_bytes=sum(v[0] for v in index['files'].values()),profile=meta,
                steps=prev,scans=sum(x['scans'] for x in a),sent=len(sent),proposal=req,status=r['status'],reason=r['reason'])
    if tag=='RE01':
        assert prev==317 and r['status']=='not_started' and r['reason']=='insufficient_segment_budget'
    else:
        assert prev==1004 and all(x['status']=='motion_completed' and not x['body']['locked'] for x in rc.values())
        for key,before in [('advance','hold265'),('after','hold968')]:
            x,y=rc[before],rc[key]
            report[key]=dict(start=x['steps'],end=y['steps'],dz_mm=1000*(y['body']['eef'][2]-x['body']['eef'][2]),
                             residual_m=y['target_minus_actual_world_m'])
    return report,trace

def frozen():
    d=root/'FS55'
    restore(d,None)
    manifest=json.loads((d/'files.json').read_bytes())
    missing=[]
    for k,h in manifest.items():
        if k.endswith('.wire'):continue
        if (d/k).exists():b=(d/k).read_bytes()
        elif (d/(Path(k).name+'.gz')).exists():b=gzip.decompress((d/(Path(k).name+'.gz')).read_bytes())
        else:
            missing.append(k)
            continue
        assert sha(b)==h,k
    return dict(manifest_sha256=sha((d/'files.json').read_bytes()),total=len(manifest),missing=sorted(missing))
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    if len(sys.argv)>1:
        assert len(sys.argv)==3
        for tag,path in zip(('RE01','RE02'),sys.argv[1:]):save(tag,Path(path))
    a,x=audit('RE01')
    b,y=audit('RE02')
    assert y.startswith(x) and a['proposal']==b['proposal']
    print(json.dumps(dict(RE01=a,RE02=b,prefix_sha256=sha(x),FS55=frozen()),indent=2))

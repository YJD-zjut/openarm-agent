"""Read-only comparison of first release segments. No continuation of an unknown action."""
import gzip,json,sys,hashlib
from r03f_evidence import root,events
from rua_f.loads import channels

def report(tag):
    d=root/tag
    log=events(tag)
    loads='evaluation/loads.jsonl.gz'
    assert hashlib.sha256((d/loads).read_bytes()).hexdigest()==json.loads((d/'files.json').read_bytes())[loads]
    reader=lambda f:map(json.loads,gzip.open(d/f))
    data=[]
    for a,b in zip((r for r in reader('a11.jsonl.gz') if not r['terminal']),reader(loads),strict=True):
        assert a['time']==b['solve_s']
        z=channels(b,[0,0,1])
        assert list(z)==b['solve_z_N']
        o=a['objects']['19']
        data.append(dict(key=a['key'][0],action=a['action'],sample=a['index'],table_link=1 in o['links'],
                         t=b['solve_s'],hand_N=z[0],table_N=z[1],weight_N=b['weight_N'],
                         pre_vz_mm_s=b['pre_vz']*1000,gap_mm=o['clearance']*1000,error=a['error']))
    start=next(i for i,v in enumerate(data) if v['action']=='release')
    series=[x for x in data if x['key']==data[start]['key']]
    audit=list(map(json.loads,(d/'control/audit.jsonl').read_bytes().splitlines()))
    cmd,=[c for c in audit if c['receipt']['execution']==series[0]['key']]
    assert len(series)==25*cmd['receipt']['steps']
    bad=next((x for x in series if x['error']),None)
    if bad:
        assert cmd['receipt']['first']['sample']==bad['sample'] and log[-1]['unknown'] and log[-1]['locked']
        assert not any(x['kind']=='dispatch' for x in log[next(i for i,v in enumerate(log) if v['kind']=='isolated'):])
    # Zero here means exactly zero solved vertical component, not an operational tolerance.
    zero=next((x for x in series if x['table_N']==0),None)
    def extract(x):
        if x:return {k:v for k,v in x.items() if k not in ('key','action')}
    return dict(tag=tag,pre=extract(data[start-1]),first_zero=extract(zero),first_error=extract(bad),
                recorded_tail=extract(series[-1]),status=cmd['receipt']['status'])
if __name__=='__main__':
    if not __debug__:raise RuntimeError('checks required')
    for t in sys.argv[1:]:print(json.dumps(report(t),allow_nan=False))

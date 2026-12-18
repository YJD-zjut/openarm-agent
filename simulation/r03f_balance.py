"""Independent solve and handoff checks. No physical steps."""
import gzip,hashlib,json,sys
import numpy as np
from r03f_evidence import root,events
from rua_f.loads import channels

def check(tag,ref,*,prefix=False):
    d=root/tag
    e=events(tag)
    file=d/'evaluation/loads.jsonl.gz'
    assert hashlib.sha256(file.read_bytes()).hexdigest()==json.loads((d/'files.json').read_bytes())['evaluation/loads.jsonl.gz']
    trace=(d/'evaluation/trace.jsonl').read_bytes()
    old=(root/ref/'evaluation/trace.jsonl').read_bytes()
    assert (old.startswith(trace) if prefix or ref=='FS02' else old==trace)
    rows=list(map(json.loads,gzip.open(file)))
    pts=[r for r in map(json.loads,gzip.open(d/'a11.jsonl.gz')) if not r['terminal']]
    assert len(rows)==len(pts)==25*len(trace.splitlines())
    f=np.array([channels(x,[0,0,1]) for x in rows])
    np.testing.assert_allclose(f,[r['solve_z_N'] for r in rows],rtol=0,atol=0)
    for i,(x,r) in enumerate(zip(rows,pts)):
        assert x['solve_s']==r['time'] and abs(x['post_s']-.002*(i+1))<1e-8
        if i:assert x['pre_vz']==rows[i-1]['post_vz']
    err=np.array([r['balance_N'] for r in rows])
    print(tag,len(rows),'weight',rows[0]['weight_N'],'peak balance',abs(err).max(),
          'rms',np.mean(err**2)**.5)
    for x in e:
        if x['kind']!='receipt':continue
        p=x['result'].get('physical_feedback')
        if not p or not p.get('actual_steps'):continue
        a,b=p['start_step']*25,p['end_step']*25
        first=np.flatnonzero(f[a:b,1]>0)
        print(x['call_id'],b//25,'first table solve',int(first[0])+a if first.size else None,
              'final tick hand/table/other/compression',f[b-1].round(5),
              'table min/max final 25',f[b-25:b,1].min(),f[b-25:b,1].max())
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    for tag in sys.argv[1:]:check(tag,dict(FS10='ES16',FS11='FS02')[tag])

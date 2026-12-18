"""Recompute by contact point and read raw clocks, independent of scorer."""
import gzip,sys,hashlib,json,re
from pathlib import Path
from .peer_agent import img
if not __debug__:raise RuntimeError('assertions required')


def sha(x):return hashlib.sha256(x).hexdigest()
def rows(f):return list(map(json.loads,f.read_bytes().splitlines()))
def trace(p):return (p/'evaluation/trace.jsonl').read_bytes()


def load(p,ref):
    b=trace(p)
    assert (b==trace(ref) if ref.name=='ES16' else trace(ref).startswith(b))
    arr=list(map(json.loads,gzip.open(p/'evaluation/loads.jsonl.gz')))
    raw=[x for x in map(json.loads,gzip.open(p/'a11.jsonl.gz')) if not x['terminal']]
    assert len(arr)==len(raw)==25*len(b.splitlines())
    maxerr=0.
    for i,(x,t) in enumerate(zip(arr,raw)):
        assert x['solve_s']==t['time'] and abs(x['post_s']-.002*(i+1))<1e-8
        if i:assert x['pre_vz']==arr[i-1]['post_vz']
        z=dict(hand=0.,table=0.,other=0.)
        for c in x['contacts']:
            assert 19 in c['body'] and (6 in c['geom'])==(c['role']=='table')
            if c['force_N'] is not None:z[c['role']]+=c['force_N'][2]
        err=.055*(x['post_vz']-x['pre_vz'])/.002+.055*9.81-sum(z.values())-x['passive_z_N']
        maxerr=max(maxerr,abs(err))
        assert list(z.values())==x['solve_z_N'][:3]
    print(p.name,len(arr),maxerr)
    for e in rows(next(p.glob('?'*32+'.jsonl'))):
        v=e.get('result',{}).get('physical_feedback')
        if v and v['actual_steps']:
            last=arr[v['end_step']*25-1]
            print(e['call_id'],v['end_step'],last['solve_z_N'])


def timing(p,rev):
    events=rows(next(p.glob('?'*32+'.jsonl')))
    by={x['kind']:x for x in events}
    wire=re.sub(rb'@R02PNG([0-9a-f]{64})@',lambda m:img(rev,m[1].decode()),(p/'1.wire.refs').read_bytes())
    r=json.loads((p/'candidate-1.json').read_bytes())
    assert sha(wire)==r['wire'] and sha((p/'1.response').read_bytes())==r['response_sha']
    msg=json.loads((p/'1.response').read_bytes())['choices'][0]['message']
    call,=msg['tool_calls']
    assert call['function']['name']=='observe' and call['id']==by['receipt']['call_id']
    assert r['captured']<=r['send_ns']<=r['response_ns']<=r['ready_ns']<=by['loaded_arrival']['wall_ns']<=by['read']['wall_ns']
    assert by['loaded_outcome']['status']=='read' and not by['end']['unknown']
    print(p.name,r['wire'],r['spent'],[(r[k]-r['captured'])/1e6 for k in ('send_ns','response_ns')],
          by['loaded_outcome']['step']-by['loaded_boundary']['step'])


if __name__=='__main__':
    root=Path(sys.argv[1])
    for i,ref in [('FS10','ES16'),('FS11','FS02')]:load(root/i,root/ref)
    assert trace(root/'FS12').startswith(trace(root/'FS13'))
    for i in ['FS12','FS13']:timing(root/i,sys.argv[2])
    parent=json.loads((root/'FS13/candidate-1.json').read_bytes())
    for name in ('FS14','FS15'):
        p=root/name
        assert trace(root/'FS12').startswith(trace(p))
        m=json.loads((p/'matched.json').read_bytes())
        assert (m['wire'],m['call'])==(parent['wire'],parent['call'])
        assert m['due_ns']-m['received']==parent['ready_ns']-parent['received']
        ev=rows(next(p.glob('?'*32+'.jsonl')))
        by={x['kind']:x for x in ev}
        assert m['due_ns']<=m['ready_ns']<=by['loaded_arrival']['wall_ns']<=by['receipt']['wall_ns']
        assert by['loaded_outcome']['status']=='read'
        print(name,by['loaded_outcome']['step']-by['loaded_boundary']['step'],
              (by['receipt']['wall_ns']-m['captured'])/1e6,(m['ready_ns']-m['due_ns'])/1e6)

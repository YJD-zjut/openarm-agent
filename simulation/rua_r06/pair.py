"""Recheck PAIR1 on the independent archived traces. No physical sampling."""
from pathlib import Path
import numpy as np
import json,sys


def review(root):
    out={}
    rgb=[]
    def read(key):return json.loads((root/(key+'.json')).read_bytes())
    for kind in ('serial','parallel'):
        r=read(kind)
        start=r['start']
        rows=r['rows']
        events=list(map(json.loads,(root/(kind+'-stream.jsonl')).read_bytes().splitlines()))
        assert r['mode']==kind and not r['lock'] and r['status']=='completed'
        close,=[x['initial_time'] for x in read(kind+'-stages') if x['label']=='close' and 'initial_time' in x]
        bound=max(x['capture_ns'] for x in rows if x['sim_s']<close)
        assert bound==read('phase')[kind]['bound_ns']
        keys=set()
        for e,x in zip(events,rows,strict=True):
            assert e['run']==x['run']==r['run']
            assert all(e[k]==x[k] for k in ('reference','file','revision','camera','state_id','evidence','published_ns'))
            assert e['captured_ns']==x['capture_ns']<=e['sensor_ready_ns']<=x['published_ns']<=x['received_ns']<=x['ready_ns']
            assert e['time_s']==x['sim_s']
            key=x['reference'],x['revision']
            assert key not in keys
            keys.add(key)
        pre=[x for x in rows if start<=x['capture_ns']<=x['ready_ns']<=bound]
        assert len(pre)==read('phase')[kind]['preclose_inside']
        out[kind]=dict(packets=len(rows),preclose=len(pre),
                       during=sum(start<=x['capture_ns']<=x['ready_ns']<=r['end'] for x in rows))
        rgb.append({(x['camera'],x['sim_s']):x['rgb_sha256'] for x in rows})
        assert len(rgb[-1])==len(rows)
    assert rgb[0].keys()==rgb[1].keys()
    out['unequal_rgb_hashes']=sum(v!=rgb[1][k] for k,v in rgb[0].items())
    assert read('serial-contacts')==read('parallel-contacts')
    with np.load(root/'serial-physics.npz') as a,np.load(root/'parallel-physics.npz') as b:
        assert set(a.files)==set(b.files)
        out['physics_equal']={k:bool(np.array_equal(a[k],b[k])) for k in a.files}
        out['samples']=len(a['time'])
    return out
if __name__=='__main__':print(json.dumps(review(Path(sys.argv[1])),indent=2))

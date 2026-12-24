"""Independent, local-only audit of Monitor originals. Argument: research/r05_monitor."""
import io,sys,tarfile,hashlib,json
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
def sha(x):return hashlib.sha256(x).hexdigest()
def pack(name):
    path=root/name
    with tarfile.open(path) as t:
        out={}
        for m in t:
            if m.isfile():
                assert m.name not in out
                out[m.name]=t.extractfile(m).read()
    print(name,sha(path.read_bytes()),len(out))
    return out
a={Path(k).name:v for k,v in pack('M05-POST17/raw.tar.xz').items()}
p=pack('M03-B03D/pair.tar.xz')
ref={}
for mode in ['S32','S33']:
    tag='R05M-M03-'+mode
    read=lambda k:json.loads(p[tag+'/'+k+'.json'])
    assert read('release')['absent'] and read('release')['pids']==read('birth')['pids']
    assert p[tag+'/watch.exit'].strip().endswith(b'0')
    for i in (41,42):
        rid=tag+'-turn'+str(i)
        s='service/'+rid
        assert read(s+'.wire')==dict(json.loads(a[f'{i}.request.json']),client_request_id=rid)
        r=read(s+'.response')
        ident=read(s+'.identity')
        assert ident['worker_pid']==read('birth')['pids']['worker']
        assert r['client_request_id']==rid and r['bridge_request_id']==ident['bridge_id']
        ids=[]
        for line in p[tag+'/service/requests/'+rid+'/tokens.jsonl'].splitlines():
            x=json.loads(line)
            assert x['start']==len(ids)
            ids+=x['token_ids']
        assert ids==r['token_ids'] and len(ids)==r['usage']['completion_tokens']
        if i==41:assert r['template']==json.loads(a['41.response.json'])['template']
        key=(r['template'],ids,r['revision'],r['images'],r['prompt_tokens'])
        assert ref.setdefault(i,key)==key
        if mode=='S33':assert read(s+'.adaptation')['methods_restored']
        print(mode,i,r['prompt_tokens'],len(ids),r['peak_bytes']/2**30,r['seconds'],r['choices'][0]['message']['tool_calls'][0]['function'])
p=pack('M04-B01F/physical.tar.xz')
rootf=root/'M04-B01F'
raw=lambda b:np.load(io.BytesIO(b['physics.npz']),allow_pickle=False)
orig=raw(a)
for case,info in json.loads((rootf/'audit.json').read_bytes()).items():
    b={Path(k).name:v for k,v in p.items() if k.startswith('runs/'+info['run']+'/')}
    sums={k:v for v,k in (l.split() for l in (rootf/(case+'.sha256')).read_text().splitlines())}
    assert all(sha(v)==sums[k] for k,v in b.items())
    z=raw(b)
    t=z['time']
    k=np.searchsorted(orig['time'],8.876000001,side='right')
    assert all(np.array_equal(orig[field][:k],z[field][:k]) for field in ['time','qpos','qvel','ctrl'])
    c=json.loads(b['contacts.json'])
    assert c[:k]==json.loads(a['contacts.json'])[:k] and len(c)==len(t)
    print(case,len(b),len(sums),k,t[k-1],len(t))
    if case.endswith('D'):
        start=json.loads(b['layout.json'])['block0']
        x=z['qpos'][:,start:start+3]
        near=[{v for pair in row if 'block0' in pair for v in pair} for row in c]
        pads={'openarm_right_'+side+'_finger_collision' for side in ('left','right')}
        assert any(pads<=r and 'front_table' not in r for r in near)
        last=max(i for i,r in enumerate(near) if 'front_table' not in r or r&pads)
        stages=[v for v in json.loads(b['stages.json']) if 'actual_tcp' in v]
        rel,=[v for v in stages if v['label']=='release']
        retreat,=[v for v in stages if v['label']=='withdraw']
        assert retreat['initial_time']>=rel['finished_time']-1e-8
        print('rise xy support withdrawZ',x[:,2].max()-x[40,2],np.linalg.norm((x[-1]-x[40])[:2]),t[-1]-t[last+1],retreat['actual_tcp'][2][3]-rel['actual_tcp'][2][3])
rows=json.loads((root/'M04-B01D/evidence.json').read_bytes())['rows']
assert rows[1]['result']['error']=='stale_snapshot'
for row in rows[2:5]:
    g=row['result']['geometry']
    assert not row['result']['executed'] and row['result']['dispatch_authorization'] is None
    print('scope',g['requested_xy'],g['table_edge_margins_xy'],np.array(g['high_low_min_wrist_distance'])-g['shoulder_to_wrist_upper_bound'],row['result']['nominal_route_found'])
assert rows[5]['result']['status']=='stopped' and rows[7]['result']['status']=='completed'

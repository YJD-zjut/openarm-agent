"""Read-only Monitor B comparison. Pass management fec9d0f research/r07_monitor/B."""
from pathlib import Path
import hashlib,base64,json,sys,io,tarfile
from PIL import Image
import numpy as np

def digest(b):return hashlib.sha256(b).hexdigest()

def check(root,tag):
    folder=root/('M05-R07'+tag)
    inventory={x.split('\t')[2]:x.split('\t')[0] for x in (folder/'inventory.tsv').read_text().splitlines()[1:]}
    report=json.loads((root/'I01-R07BE3'/(tag+'.json')).read_bytes())
    with tarfile.open(folder/'core.tar.xz') as t:
        files={m.name:t.extractfile(m).read() for m in t if m.isfile()}
    assert all(digest(b)==inventory[k] for k,b in files.items())
    def load(k):return json.loads(files['run/'+k+'.json'])
    events=load('events')
    follow,=events['research_followups']
    p=np.load(io.BytesIO(files['run/physics.npz']))
    t=p['time']
    end=int((t<=events['sim_s']+1e-9).sum())
    prefix=int((t<=follow['sim_s']+1e-9).sum())
    assert end==report['samples_excluding_passive'] and prefix==report['prefix_count']
    layout=load('layout')
    obj,ref=layout['block0'],layout['block1']
    xyz=p['qpos'][:end,obj:obj+3]
    refxy=p['qpos'][:prefix,ref:ref+2]
    idx=np.abs(t-load('stages')[0]['initial_time']).argmin()
    goal=refxy[idx]-[0,.12]
    error=np.linalg.norm(xyz[-1,:2]-goal)
    assert abs(error-report['error_xy_m'])<1e-8
    contacts=load('contacts')
    links=[set(l for pair in row if 'block0' in pair for l in pair if l!='block0') for row in contacts[:end]]
    last=max((i for i,x in enumerate(links) if x!={'front_table'}),default=-1)
    only=float(t[end-1]-t[min(last+1,end-1)])
    assert abs(only-report['supported_s'])<1e-8
    score=None
    for k,data in files.items():
        if not k.endswith('.wire.json'):continue
        q=json.loads(data)
        r=json.loads(files[k.replace('.wire.json','.response.json')])
        assert r['client_request_id']==q['client_request_id']==report['receipt']['used']
        assert q['source']==r['source'] and q['description']==r['description']=='red block'
        assert not r['grasp_authorized'] and not q['tools'] and not q['messages']
        pixels=base64.b64decode(q['image_base64'])
        assert digest(pixels)==r['image_sha256']==q['image_sha256']
        raw,=[v for f,v in files.items() if f.endswith('d415.npz')]
        frame=np.load(io.BytesIO(raw))
        np.testing.assert_array_equal(np.asarray(Image.open(io.BytesIO(pixels))),frame['rgb'])
        stream=[json.loads(row) for row in files['run/stream.jsonl'].splitlines()]
        record,=[x for x in stream if x['evidence']=='sha256:'+digest(raw)]
        assert record['revision']==report['receipt']['selected_revision']
        prob=np.load(io.BytesIO(base64.b64decode(r['probability_npz_base64'])))['probability']
        assert digest(prob.astype('<f4').tobytes())==r['probability_array_sha256']
        score=float(prob.max())
    print(tag,len(files),prefix,end,report['receipt']['selected_revision'],score,'err_mm',round(error*1000,3),'support_s',round(only,4),sorted(links[-1]))
    return [p[k][:prefix].tobytes() for k in ('time','qpos','qvel','ctrl')]+[contacts[:prefix]]

if __name__=='__main__':
    assert __debug__
    for a,b in [('BL1','BL2R'),('BL3','BL4')]:
        assert check(Path(sys.argv[1]),a)==check(Path(sys.argv[1]),b)
        print(a,b,'prefix matched')

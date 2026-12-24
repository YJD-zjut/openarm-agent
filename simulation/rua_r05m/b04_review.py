"""Monitor: read-only evidence audit of Scientist B04. No simulator or model."""
import base64
import io
import json
import os
import tarfile
from pathlib import Path

import numpy as np
from PIL import Image
from .paired_successor_review import rows, sha, verify_candidate

root = Path.home()/'evorua-sim-runtime/R05M-sources/B04-84e027eb'
archive = root/'originals.tar.xz'
assert sha(archive.read_bytes())=='202b604c617e67d6be5c7a5e24aab4d56965f23215769291720b85130b17bdc3'
idx=json.loads((root/'index.json').read_bytes())
expected={k:v for case in idx.values() for k,v in case['files'].items() if v[2]}
results={}
with tarfile.open(archive,'r|xz') as t:
    for name,case in idx.items():
        run=case['run']
        buf={}
        for _ in range(sum(v[2] for v in case['files'].values())):
            member=t.next()
            assert member.isfile() and member.name in case['files']
            data=t.extractfile(member).read()
            assert expected.pop(member.name)==[sha(data),len(data),True]
            if member.name.startswith(run+'/'):
                buf[member.name[len(run)+1:]]=data
        ledger=rows(next(v for k,v in buf.items() if len(k)==38 and k.endswith('.jsonl')))
        def one(kind):
            x,=[x for x in ledger if x['kind']==kind]
            return x
        audit=rows(buf['control/audit.jsonl'])
        c=audit[-1]
        n,e=c['start'],c['end']
        assert all(not a['errors'] and a['scans']==25*(a['end']-a['start']) for a in audit)
        clock=rows(buf['clock.jsonl'])
        s={v['step']:v for v in clock if v['kind']=='sample'}
        change,=[v for v in clock if v['kind']=='renderer_change_after_sample']
        assert change['step']==16 and change['ns']<s[20]['ns']
        tokens=0
        pixels=[]
        dx=[]
        for i,(kind,step,file) in enumerate([('queued_only',10,'0.npz'),('consume_review',20,'frame-20.npz')],1):
            packet=json.loads(buf[f'candidate-{i}.json'])
            assert packet==one(kind)['packet'] and packet['source']['run']==run and packet['source']['step']==step
            wire=buf[f'{i}.wire']
            tokens+=verify_candidate(packet,wire,buf[f'{i}.response'])
            assert packet['call'][1]=='shift_world'
            dx.append(packet['call'][2]['delta_m'][0])
            if i==2:
                assert packet['source']['evidence']=='sha256:'+sha(buf[file])
                assert change['ns'] < packet['source']['capture_ns'] <= packet['send_ns']
            urls=[p['image_url']['url'] for m in json.loads(wire)['messages'] if isinstance(m['content'],list)
                  for p in m['content'] if p['type']=='image_url']
            with np.load(io.BytesIO(buf[file]),allow_pickle=False) as f:
                for cam,url in zip(('agentview','robot0_eye_in_hand'),urls,strict=True):
                    rgb=np.asarray(Image.open(io.BytesIO(base64.b64decode(url.split(',')[1]))).convert('RGB'))
                    assert np.array_equal(rgb,f[cam])
                    pixels.append(sha(rgb.tobytes()))
        assert one('resolved_shift')['cid']==packet['call'][0]
        np.testing.assert_allclose(c['cmd']['xyz'],np.add(s[n]['eef'],packet['call'][2]['delta_m']),atol=1e-10)
        first,=[x for x in clock if x['kind']=='input' and x['step']==n+1]
        assert first['ns']>=packet['ready_ns'] and first['u'][0]*dx[-1]>0
        pos={}
        scans=0
        for line in io.BytesIO(buf['evaluation/a11.jsonl']):
            r=json.loads(line)
            if r['time']<s[n]['sim']-1e-9: continue
            x=r['objects']['19']
            assert not x['links'] and {(g-14)//2 for g,b,ok in r['fingers'] if ok and b==19}=={0,1}
            scans+=1
            pos[round(r['time'],8)]=x['xyz'][0]
        assert len(pos)==25*(e-n)+1
        xs=[pos[round(s[j]['sim'],8)] for j in range(n,e+1)]
        results[name]=dict(run=run,steps=e,tokens=tokens,dx=dx,pixels=pixels,first=n+1,rows=scans,
                           relative_s=(packet['ready_ns']-s[81]['ns'])/1e9,object_mm=((np.array(xs)-xs[0])*1000).tolist())
        print(name,dx,n+1,e,results[name]['object_mm'][-1],flush=True)
    assert not expected and t.next() is None
(Path(os.environ['R04_OUTPUT'])/'review.json').write_text(json.dumps(results,indent=2))

"""Independent R07-A monitor check; unpack management fdebf039:research/r07_monitor first."""
from pathlib import Path
import json,tarfile,sys,hashlib,math,io
import numpy as np
from xml.etree import ElementTree as ET
from collections import Counter

def read(file):
    return json.loads(file.read_bytes())

def unpack(file):
    with tarfile.open(file) as t:
        return {m.name:t.extractfile(m).read() for m in t if m.isfile()}

def sha(d):
    return hashlib.sha256(d).hexdigest()

def cross(folder,place):
    w=folder/'M05-R07W1'
    inventory={s.split()[2]:s.split()[0] for s in (w/'inventory.tsv').read_text().splitlines()}
    raw=unpack(w/'evidence.tar.xz')
    prior=unpack(place)
    for k,v in raw.items():assert inventory[k]==sha(v)
    for k in ('contacts.json','physics.npz'):
        assert sha(prior[k])==inventory[k]
    p=np.load(io.BytesIO(prior['physics.npz']))
    assert len(p['time'])==len(json.loads(prior['contacts.json']))==1734
    assert all(json.loads(raw[str(i)+'.response.json'])['synthetic'] for i in range(12))
    print('W1',len(inventory),len(raw),'same hashes, prior samples',len(p['time']))
    v6=read(folder/'I01-R07V6/result.json')
    v4=read(folder/'I01-R07V4/result.json')
    v2=read(folder/'I01-R07V2/summary.json')
    totals=Counter()
    for tag,run in v2['runs'].items():
        f=Path('rua_r07/results')/tag/'subset.tar.xz'
        assert sha(f.read_bytes())==v6[tag]['subset']
        data={k[len(run)+1:]:v for k,v in unpack(f).items() if k.startswith(run+'/')}
        def rows(k):return list(map(json.loads,data[k].splitlines()))
        ledger=rows(next(k for k in data if len(k)==38 and k.endswith('.jsonl')))
        obs=[(e['step'],e['eef']) for e in rows('clock.jsonl') if e['kind']=='sample']
        receipts=[e['result']['body'] for e in ledger if e['kind']=='receipt' and e['result'].get('execution')]
        phys=rows('evaluation/a11.jsonl')
        inputs=[x for x in phys if not x['terminal']]
        totals.update(scans=len(inputs),steps=len(inputs)//25)
        for key,stream in [('sample_values',obs),('receipt_values',[(x['steps'],x['eef']) for x in receipts])]:
            assert v6[tag][key]=={'24':len(stream)}
            for step,eef in stream:
                batch=inputs[25*(step-1):25*step]
                assert [x['index'][1] for x in batch if x['tcp']==eef]==[24]
                assert abs(step*.05-batch[23]['time']-.004)<1e-8
        for k,v in data.items():
            if k.endswith('.response'):
                usage=json.loads(v)['usage']
                totals.update(requests=1,tokens=usage['total_tokens'],generated=usage['completion_tokens'])
        geom=[g for b in ET.fromstring(data['actual.xml']).find('worldbody').iter() if b.tag in ('body','worldbody') for g in b.findall('geom')]
        radii=[math.hypot(*map(float,geom[i].get('size').split())) for i in (69,72)]
        for c in v4[tag]['closures']:
            seg=[x for x in phys if x['key'][0]==c['execution']]
            z=min(min(point[2]-r for point,r in zip(x['pads'],radii))-(2*x['objects']['19']['xyz'][2]-x['objects']['19']['clearance']) for x in seg)
            assert abs(1000*z-c['min_pad_above_top_bound_mm'])<1e-6
            print(tag,c['turn'],'conservative clearance mm',round(z*1000,3),'monitor bound',c['min_pad_above_top_bound_mm'])
        print(tag,'samples',len(obs),'receipts',len(receipts))
    print(dict(totals))
    for key,val in totals.items():assert val==(v2 if key in ('steps','scans') else v2['total'])[key]

if __name__=='__main__':
    cross(*map(Path,sys.argv[1:]))

"""Read-only cross-check. python independent.py <R06-B directory> <E02/index.tsv>."""
import io, sys, json, hashlib, tarfile
from pathlib import Path
import numpy as np
b=Path(sys.argv[1])
v=b/'I01-R06BVIEW1'
manifest={n:h for h,n in (s.split() for s in (v/'manifest.sha256').read_text().splitlines())}
prior={n:h for h,_,n in (s.split('\t') for s in Path(sys.argv[2]).read_text().splitlines())}
with tarfile.open(b/'M05-R06BPLACE1/evidence.tar.xz') as tar:
    files={m.name:tar.extractfile(m).read() for m in tar if m.isfile()}
assert all(hashlib.sha256(d).hexdigest()==manifest[n] for n,d in files.items())
print('archive, full',len(files),len(manifest))
for n in ('physics.npz','contacts.json','window.json'):
    print(n,'same as E02',manifest[n]==prior[n])
read=lambda n:json.loads(files[n])
for i in range(10):
    assert read(f'{i}.response.json')['synthetic']=='offline protocol only'
assert len(read('operations.json'))==2 and read('4.followup.json')['task'].encode() in files['5.request.json']
p=np.load(io.BytesIO(files['physics.npz']))
t=p['time']
pos=p['qpos'][:,18:21]*1000
contacts=read('contacts.json')
def touching(i):
    return {s for pair in contacts[i] if 'block0' in pair for s in pair if s!='block0'}
stream=list(map(json.loads,files['stream.jsonl'].splitlines()))
rows=json.loads((v/'observed.json').read_text())
assert len(stream)==2*len(rows)==130
for i,r in enumerate(rows):
    a,c=stream[2*i:2*i+2]
    assert a['state_id']==c['state_id']==r['state'] and a['time_s']==c['time_s']==r['t']
    assert c['captured_ns']-a['captured_ns']==r['recorded_delta_ns']
    assert r['both']==all(a['contacts'].values()) and r['identity'] is None
    votes={x['signed']>0 for x in (r['static'],r['rigid']) if x and 2*x['covered']>x['expected']}
    assert r['appearance'] is (votes.pop() if len(votes)==1 else None)
print('unknown',sum(r['appearance'] is None for r in rows),'delta ms',np.array([min(x['recorded_delta_ns'] for x in rows),max(x['recorded_delta_ns'] for x in rows)])/1e6)
j,k,l=np.searchsorted(t,[rows[i]['t'] for i in (0,34,64)],side='right')-1
assert len(t)==len(contacts)==1734 and len(t)-l==121
m=l
while m>0 and touching(m-1)=={'front_table'}:m-=1
print(j,k,l,'lift',pos[k,2]-pos[j,2],touching(k),'net XY',np.linalg.norm(pos[l,:2]-pos[j,:2]))
print('table seconds, span mm',t[l]-t[m],np.ptp(pos[m:l+1],axis=0))
print('tcp rise mm rev95->129',1000*(stream[128]['tcp_m'][2]-stream[94]['tcp_m'][2]))
proj=json.loads((b/'I01-R06BBASE1/projection.json').read_text())
assert len(proj)==30
active=True
for r,x in zip(rows[35:],proj):
    active=active and r['both']
    assert x['revision']==r['revision'] and x['original']==r['appearance'] and active==x['continuous_bilateral']
    y=x['renewed']
    assert active==(y is not None)
    assert x['appearance'] is (y['signed']>0 if y and y['covered']*2>y['expected'] else None)
for key in ('original','appearance'):
    print(key,[x['revision'] for x in proj if x[key] is not None and x['continuous_bilateral']])
print('first loss',next(x['revision'] for x in proj if not x['continuous_bilateral']))

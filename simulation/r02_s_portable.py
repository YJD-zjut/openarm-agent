"""Offline review from a checkout only. Run without -O in simulation/."""
from pathlib import Path
import json, hashlib, gzip
from r02_pack import restore
if not __debug__: raise RuntimeError('assertions required')
root=Path('r02_evidence/S-runtime')
def rows(p):return [json.loads(x) for x in p.read_bytes().splitlines()]
def sha(data):return hashlib.sha256(data).hexdigest()
for p in root.iterdir():
 if not p.is_dir():continue
 restore(p,None)
 for k,h in json.loads((p/'files.json').read_bytes()).items():
  if (p/k).is_file():assert sha((p/k).read_bytes())==h,k
for label,h in [('b7','ba84afa4b7a1d3f81795d32bc7d38f4da1f6407dd4a5adf23f0e686ffb6d2f64'),('b9','97cf231272c5619e60823721bcae0f5270043806506a4fe52a9e5e38d79a0442')]:
 p=root/('S04-'+label)/'evaluation'
 assert sha((p/'trace.jsonl').read_bytes())==h
 assert json.loads((p/'extension.json').read_bytes())['verdict']=='short_hold'
p=root.parent/'S-contact-supplement'
for name,m in json.loads((p/'manifest.json').read_bytes()).items():
 raw=(p/name).read_bytes()
 assert sha(raw)==m['compressed_sha256']
 data=gzip.decompress(raw)
 tag=name.rsplit('-',1)[0]
 assert sha(data)==m['sha256']==json.loads((root/tag/'files.json').read_bytes())[m['original']]
 if not name.endswith('-a11.jsonl.gz'):continue
 records=[json.loads(l) for l in data.splitlines()]
 audit=rows(root/tag/'control/audit.jsonl')
 if tag=='S03-loaded':
  hold,=[r for r in audit if (r.get('cmd') or {}).get('hold_steps')==12]
  i=next(i for i,r in enumerate(records) if r['key'][0]==hold['receipt']['execution'])
  assert i>0 and len({tuple(r['ctrl'][-2:]) for r in records[i-1:i+301]})==1
  assert all(r['u'][-1]==0 for r in rows(root/tag/'evaluation/trace.jsonl')[hold['start']:hold['end']])
  assert json.loads((root/tag/'evaluation/extension.json').read_bytes())['verdict']=='short_hold'
 else:
  r=audit[-1]['receipt']
  assert r['first']['part']=='palm' and r['first']['reason']=='forbidden'
  x,=[x for x in records if x['key'][0]==r['execution'] and x['index']==r['first']['sample']]
  print(tag,x['index'],[(a,b) for _,_,a,b,*_ in x['pairs'] if 2<=a<=17 or 2<=b<=17])
print('archived subset, historical trace digests, jaw targets and palm events verified')

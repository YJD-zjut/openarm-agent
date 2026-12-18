"""Independent original-log integrity, coverage, hold and clock reconciliation."""
import gzip,hashlib,json,sys,math
from pathlib import Path
r=Path(sys.argv[1]);manifest=json.loads((r/'r03d_data/I00/manifest.json').read_text());old=json.loads((r/'r02_evidence/S-runtime/S03-loaded/files.json').read_text())
for name,m in manifest.items():
 data=(r/name).read_bytes()
 if name.endswith('.gz'):
  assert hashlib.sha256(data).hexdigest()==m['compressed'];data=gzip.decompress(data)
  key='evaluation/'+Path(name).stem.removeprefix('S03-loaded-');assert old[key]==m['sha256']
 assert hashlib.sha256(data).hexdigest()==m['sha256'];assert len(data.splitlines())==m['lines']
def gz(p):return [json.loads(l) for l in gzip.open(r/p)]
a=gz('r02_evidence/S-contact-supplement/S03-loaded-a11.jsonl.gz');pairs=gz('r02_evidence/S-contact-supplement/S03-loaded-pairs.jsonl.gz');b=gz('r03d_data/I00/S03-loaded-boundary.jsonl.gz')
assert len(a)==len(pairs)
clock_mismatches=[]
for x,p in zip(a,pairs):
 assert [x['key'],x['index'],x['terminal']]==p[:3]
 if x['time']!=p[3]:clock_mismatches.append(dict(index=x['index'],terminal=x['terminal'],a11_s=x['time'],pairs_s=p[3]))
 assert p[4]==[[q[:2],q[2:4],q[4],q[7]] for q in x['pairs']]
 assert not x['error']
assert sum(not x['terminal'] for x in a)==104*25
holds=[]
for seg in b:
 assert seg['receipt']['status']=='segment_finished' and not seg['error']
 if 'hold_steps' in (seg.get('cmd') or {}) or 'maintain' in (seg.get('cmd') or {}):
  execution=seg['receipt']['execution'];rows=[x for x in a if x['key'][0]==execution];body='19';before=next(x for x in a if x['terminal'] and x['key'][0]=='init')['objects'][body]['xyz'][2]
  holds.append(dict(execution=execution,steps=seg['end']-seg['start'],samples=len(rows),actual_elapsed_s=rows[-1]['time']-rows[0]['time'],ctrl_constant=all(x['ctrl']==rows[0]['ctrl'] for x in rows),opposed_all=all({0 if v[0] in (14,15) else 1 for v in x['fingers'] if str(v[1])==body and v[2]}=={0,1} for x in rows),unsupported_all=all(not x['objects'][body]['links'] for x in rows),rise_reference='initialization terminal supported object height',min_rise_m=min(x['objects'][body]['xyz'][2]-before for x in rows),relative_span_m=max(math.dist(rows[0]['objects'][body]['rel'],x['objects'][body]['rel']) for x in rows)))
print(json.dumps(dict(verified_manifest_items=len(manifest),scans=2600,terminal_checks=7,pair_timestamps_equal=not clock_mismatches,clock_mismatches=clock_mismatches,holds=holds,scope='single historical controlled hold, not broad stability or physical stop'),indent=2))

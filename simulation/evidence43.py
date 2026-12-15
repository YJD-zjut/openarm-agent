"""Portable last segment evidence. Whitelist numeric fields only."""
from pathlib import Path as P
import numpy as np,json,sys,hashlib
for r in {r['trace_sha']:r for r in map(json.loads,open(sys.argv[1])) if r.get('endpoint')}.values():
 d=P('../../..')/r['path'];p=d/r['endpoint']['file']
 with np.load(p) as a:
    assert len(a['history'])==54
    h=np.vstack([a['history'],np.r_[a['eef'],a['quat']]])
 t=list(map(json.loads,(d/'evaluation/trace.jsonl').read_text().splitlines()))
 assert len(t)==r['endpoint']['n']
 print(json.dumps(dict(run=d.name,trace_sha=r['trace_sha'],npz_sha=hashlib.sha256(p.read_bytes()).hexdigest(),pose=h.tolist(),u=[z['u'] for z in t[-54:]])))

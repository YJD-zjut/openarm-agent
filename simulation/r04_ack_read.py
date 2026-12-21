"""Retrospective S84 acknowledgement check. No execution, no relabeling."""
from pathlib import Path
import json,sys,traceback,numpy as np
from r01_ack import confirm
from r01_d046 import verify
from r01_reconcile import digest
p=Path('runs/2be68ba75e6d464f8ca4ef83ca9f39d3')
rows=list(map(json.loads,(p/'control/audit.jsonl').read_bytes().splitlines()));r=rows[-1]
with np.load(p/'15.npz',allow_pickle=False) as z:data=dict(z)
proof=json.loads(str(data['boundary']))
for name,call in [('confirm',lambda:confirm(p,dict(execution=r['receipt']['execution'],revision=r['revision']),r['cmd'],r['start'],data,proof,window=True)),('verify',lambda:verify(p,[digest(a) for a in rows[:-1]],data,proof))]:
 try:print(name,call())
 except Exception:traceback.print_exc()
print('receipt',r['receipt'],'error',r['error'],'data error',str(data['error']))
print('proof',proof)
print('coverage_errors',r['errors'])

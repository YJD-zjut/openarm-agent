"""Independent raw C15/C16 prefix and first-contact accounting; zero integration."""
import gzip,json,sys
from pathlib import Path
root=Path(sys.argv[1]);out={};ref=None
for name in ['C15','C16-open','C16-current_state','C16-last_target']:
 p=root/name;trace=(p/'evaluation/trace.jsonl').read_bytes().splitlines()
 if ref is None:ref=trace[:55]
 assert trace[:55]==ref
 audit=[json.loads(l) for l in (p/'control/audit.jsonl').open()][-1]
 first=audit['receipt']['first'];data=[json.loads(l) for l in gzip.open(p/'a11.jsonl.gz')]
 key=audit['receipt']['execution'];segment=[r for r in data if r['key'][0]==key]
 hit=next((r for r in segment if r['index']==first['sample']),None) if first else None
 out[name]=dict(prefix_55_identical=True,status=audit['receipt']['status'],first=first,matched_substep=hit is not None,contacts=hit['fingers'] if hit else None,tcp=hit['tcp'] if hit else None,time=hit['time'] if hit else None,stop_confirmed=audit['receipt']['stop_confirmed'])
print(json.dumps(out,indent=2))

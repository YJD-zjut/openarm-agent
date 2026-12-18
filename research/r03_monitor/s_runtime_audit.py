"""Independent accounting of preserved opt-in S runtime evidence."""
import json,sys,gzip
from pathlib import Path
root=Path(sys.argv[1]);out={}
for name in ['S-interface','S01-limit','S03-loaded','S04-b7','S04-b9','S04-autonomous3302','S04-autonomous4102','S03-handoff-D0','S03-handoff-D1','S03-handoff-D2']:
 p=root/name;ledger=[json.loads(l) for l in (p/'control/audit.jsonl').open()];trace=(p/'evaluation/trace.jsonl').read_bytes().splitlines()
 end=0;segments=[]
 for a in ledger:
  assert a['start']==end;end=a['end'];steps=end-a['start'];assert a['scans']==25*steps and a['receipt']['steps']==steps
  segments.append(dict(start=a['start'],end=end,cmd=a['cmd'],status=a['receipt']['status'],first=a['receipt']['first']))
 assert end==len(trace)
 responses=[json.loads(f.read_text()) for f in p.glob('*.response')]
 assert all('usage' in x for x in responses)
 f=p/'evaluation/extension.json'
 out[name]=dict(steps=end,segments=segments,responses=len(responses),tokens=sum(x['usage']['total_tokens'] for x in responses),reported_verdict=json.loads(f.read_text()).get('verdict') if f.exists() else None)
print(json.dumps(out,indent=2))

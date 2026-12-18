"""Offline comparison within one sensor frame. No controller intervention."""
from pathlib import Path
import gzip,json,math
for tag in ('C11-3502','C14-N','C15'):
    root=Path('r03c_data')/tag
    last=json.loads((root/'control/audit.jsonl').read_bytes().splitlines()[-1])
    first=last['receipt']['first']
    with gzip.open(root/'a11.jsonl.gz') as f:
        rows=list(map(json.loads,f))[-len(last['samples']):]
    assert all(r['index']==s[:2] and r['time']==s[2] for r,s in zip(rows,last['samples']))
    i=next(i for i,r in enumerate(rows) if r['index']==first['sample'])
    a,b,c=rows[0],rows[i],rows[-1]
    assert b['fingers'] and c['terminal']
    print(tag,b['action'],first['part'],'z_mm',*[round(r['tcp'][2]*1000,3) for r in (a,b,c)],
          'after_first_ms',round((c['time']-b['time'])*1000,3),
          'net_after_mm',round(math.dist(b['tcp'],c['tcp'])*1000,3),'tail_contact',bool(c['fingers']))

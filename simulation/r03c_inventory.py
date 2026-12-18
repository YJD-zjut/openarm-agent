"""Verify all local raw originals before publishing totals. Run from simulation."""
from pathlib import Path
import hashlib,json
root=Path('r03c_data')
s=json.loads((root/'summary.json').read_bytes())
out={}
for key,v in s.items():
    raw=Path((root/key/'exit.txt').read_text().splitlines()[0])
    files=json.loads((root/key/'files.json').read_bytes())
    for name,h in files.items():
        if hashlib.sha256((raw/name).read_bytes()).hexdigest()!=h:raise RuntimeError((key,name))
    out[key]=dict(root=str(raw),files=len(files),bytes=sum((raw/n).stat().st_size for n in files),
                  steps=v['steps'],responses=sum(t['response'] for t in v['turns']),
                  usage=sum(bool(t['usage']) for t in v['turns']),tokens=v['known_tokens'],
                  file_span_s=json.loads((root/(key+'.json')).read_bytes())['file_span_s'])
print(len(out),{k:sum(d[k] for d in out.values()) for k in list(out[key])[1:]})
(root/'inventory.json').write_text(json.dumps(out,indent=1))

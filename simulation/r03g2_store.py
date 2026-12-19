"""Archive a finished detached job; an absent process alone is not completion."""
import json,sys,shutil,tempfile
from pathlib import Path
from r03f_evidence import store,root
from r03g_ledger import audit
from r03g_kinematics import audit as geometry

def save(tag):
    d=Path('runs/g2-jobs')/tag
    meta={k:(d/k).read_text() for k in ('start','exit','argv')}
    raw=Path((d/'log').read_text().splitlines()[0])
    assert raw.parent.resolve()==Path('runs').resolve()
    with tempfile.TemporaryDirectory() as td:
        f=Path(td)/tag
        shutil.copyfile(d/'log',f)
        store(f)
    meta['ledger']=audit(tag,True)
    (root/(tag+'-job.json')).write_text(json.dumps(meta,indent=2))
    if (raw/'control/audit.jsonl').exists():
        (root/(tag+'-fk.json')).write_text(json.dumps(geometry(raw),indent=2,allow_nan=False))

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    for tag in sys.argv[1:]:save(tag)

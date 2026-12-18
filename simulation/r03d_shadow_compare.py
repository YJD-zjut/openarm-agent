"""Reconstruct archived proposals on their corresponding camera captures."""
import hashlib,json,sys
from pathlib import Path
import numpy as np
from r03_plan import predict

def run(tag):
    p=Path('r03c_data')/tag
    raw=Path('runs')/json.loads(p.with_suffix('.json').read_bytes())['id']
    hashes=json.loads((p/'files.json').read_bytes())
    def check(path):
        assert hashlib.sha256(path.read_bytes()).hexdigest()==hashes[path.name]
        return path
    xml=check(raw/'actual.xml')
    frames={}
    for e in map(json.loads,next(p.glob('?'*32+'.jsonl')).read_bytes().splitlines()):
        if e['kind']=='sample':frames[e['snapshot_id']]=e['source_index']
        if e['kind']!='workspace_plan':continue
        rec=e['record']
        old=rec['prediction']
        with np.load(check(raw/(str(frames[rec['snapshot']])+'.npz'))) as z:
            shadow=predict(xml,z,z['arm_q'],old['target'],inspect_gap=True,profile=True,locate=True)
        assert shadow.pop('joints')==e['joints']
        for k in old.keys()-{'seconds'}:assert shadow[k]==old[k],k
        yield dict(ref=rec['ref'],tcp=old['target']['xyz'],path=shadow['gap_path'],seconds=shadow['seconds'])
if __name__=='__main__':print(json.dumps({t:list(run(t)) for t in sys.argv[1:]},indent=2))

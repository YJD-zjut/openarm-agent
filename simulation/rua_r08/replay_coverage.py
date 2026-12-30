"""Counterfactual annotations only, original responses are not responses to these notes."""
import json,sys,collections,base64,hashlib
from pathlib import Path
from types import SimpleNamespace as NS
from copy import deepcopy
from rua_r08.coverage import Coverage
from rua_r08.retain import historical
from rua_r08.coverage_review import review

class Base:
    def event(self,k,**data):
        if k=='coverage_note':self.note=data
    def delivery(self,*a):pass
class Reader(Coverage,Base):pass

def check(root):
    out=review(root)
    events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    prep={e['call_id']:e for e in events if e['kind']=='gallery_prepared'}
    reader=Reader()
    reader.arm=NS(run=root)
    goals={e['consumer'] for e in prep.values()}
    if not goals:return dict(run=root.name,prepared=0)
    reader.active_task_event,=goals
    reader.event('current_user_task')
    counts=collections.Counter()
    for row in out['rows']:
        assert row['delivered']
        cid=row['call']
        w=json.loads((root/f"{row['turn']}.wire").read_bytes())
        shot,=[m for m in w['messages'] if historical(m) and hashlib.sha256(base64.b64decode(m["content"][1]["image_url"]["url"].split(",")[1])).hexdigest()==prep[cid]["grid"]["image_sha256"]]
        reader.extra=deepcopy(shot)
        reader.event(**prep[cid])
        assert reader.note['previous']==row['prior']
        assert reader.extra['content'][1]==shot['content'][1]
        assert (reader.extra!=shot)==bool(row['prior'])
        counts['unchanged' if reader.extra==shot else 'would_note']+=1
        w['messages'][w['messages'].index(shot)]=reader.extra
        reader.delivery(w,dict(choices=[{}]))
    return dict(run=root.name,prepared=out['prepared'],**counts)
if __name__=='__main__':print(json.dumps([check(Path(p)) for p in sys.argv[1:]],indent=2))

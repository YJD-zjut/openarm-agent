"""Actual archived D097 review through current isolated read interface, no model."""
from concurrent.futures import Future
from pathlib import Path
import hashlib,json
from rua_r05.duplex import DuplexSession
root=Path('runs/70cd3386310f4eb6a2edc74058de63af')
paths=list(root.glob('reviews/*/result.json'));assert len(paths)==1
path=paths[0];raw=path.read_bytes();result=json.loads(raw);assert result['status']=='completed'
wires=sorted(root.glob('*.wire'),key=lambda p:int(p.stem));old=json.loads(wires[-1].read_bytes())
old_tools=[x['function']['name']for x in old['tools']];assert 'read_review'not in old_tools
s=object.__new__(DuplexSession);s.seen=set();s.source='offline archive audit'
s.diagnostic={'physical_stop':'not established'};s.unknown=s.readonly=True;s.snapshot=None
s.event=lambda *a,**kw:None;future=Future();future.set_result(result);s.review_jobs={path.parent.name:future}
new_tools=[x['function']['name']for x in s.model_tools]
assert 'read_review'in new_tools and 'schedule_review'not in new_tools
catalogue=s.actor('catalogue','read_review',{})
answer=s.actor('archived-review','read_review',{'reference':path.parent.name})
assert answer['review']==result and answer['status']=='read'
assert s.unknown and s.readonly and s.snapshot is None and not hasattr(s,'review_pool')
print(json.dumps(dict(source_run=root.name,review_file=str(path.relative_to(root)),review_sha256=hashlib.sha256(raw).hexdigest(),
 old_final_wire=wires[-1].name,old_final_wire_sha256=hashlib.sha256(wires[-1].read_bytes()).hexdigest(),
 old_final_tools=old_tools,current_isolated_tools=new_tools,catalogue=catalogue,read_result_sha256=hashlib.sha256(json.dumps(answer['review'],sort_keys=True).encode()).hexdigest(),
 completed_review_fields=list(result),isolation_preserved=True,model_generations=0,physics_steps=0,
 scope='Existing real finished review replayed via completed Future; no new inference/thread/body or delivery to original Agent. Not evidence of online use, real-time timeliness or recovery.'),indent=2))

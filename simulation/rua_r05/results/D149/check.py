"""Offline actual S028 call replay. No live instance or model dispatch."""
import copy,hashlib,json,shutil,tempfile
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from r03b import signature
from r03c import protocol
from rua_r05.plan_image_view import PlanImageMixin
from rua_r05.workspace import Session

class Candidate(PlanImageMixin,Session):
    def parse_calls(self,choice,snapshot,*,spatial):
        old=super().parse_calls(choice,snapshot,spatial=spatial)
        if not (spatial and snapshot and len(old)>1 and all(n=='invalid_batch' and a.get('error')=='unsafe concurrent actions' for _,n,a in old)):
            return old
        calls=choice['message']['tool_calls']
        if any(c['function']['name']!='plan_image' for c in calls):return old
        return protocol(choice,snapshot,spatial=spatial,additional_reads=('plan_image',))

root=Path('runs/55dcfd803a3c432dbf9a158cd9d343e1')
choice=json.loads((root/'42.response').read_bytes())['choices'][0]
events=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_text().splitlines()))
record=next(e for e in events if e['kind']=='workspace_plan' and e['record']['ref']=='p6')
sample=next(e for e in events if e['kind']=='sample' and e['snapshot_id']==record['record']['snapshot'])
with np.load(root/(str(sample['source_index'])+'.npz'),allow_pickle=False) as z:data=dict(z)
for k,h in sample['hashes'].items():assert hashlib.sha256(data[k].tobytes()).hexdigest()==h
with tempfile.TemporaryDirectory() as td:
    tmp=Path(td);shutil.copyfile(root/'actual.xml',tmp/'actual.xml')
    s=object.__new__(Candidate);s.diagnostic=None;s.unknown=s.readonly=False;s.seen=set();s.source='offline candidate'
    s.arm=SimpleNamespace(run=tmp,data=data);s.current=lambda:copy.deepcopy(sample['state'])
    s.snapshot=dict(snapshot_id=sample['snapshot_id'],state_id=sample['state']['id'],eef=sample['state']['eef'],quat=sample['state']['quat'])
    s.plans={'p6':record['record']};s.paths={'p6':record['joints']};s.bindings={'p6':signature(sample['state'],data)}
    s.log=SimpleNamespace(inflight=None,obs='archive',decide=lambda *a:None);s.event=lambda *a,**kw:None;s.feedback=lambda cid,r:r;s.extra=None
    original=super(Candidate,s).parse_calls(choice,s.snapshot,spatial=True)
    assert len(original)==2 and all(n=='invalid_batch' for _,n,_ in original)
    accepted=s.parse_calls(choice,s.snapshot,spatial=True)
    assert [n for _,n,_ in accepted]==['plan_image','plan_image']
    answers=[]
    for cid,n,args in accepted:
        result=s.actor(cid,n,args);assert result['status']=='read',result
        assert not result['executed'] and not result['new_capture'] and result['execution_authorization'] is None
        image=tmp/result['image_path'];out=Path(__file__).parent/(args['camera']+'.png');out.write_bytes(image.read_bytes())
        answers.append(dict(camera=args['camera'],result=result,image_sha256=hashlib.sha256(out.read_bytes()).hexdigest()))
    assert not s.unknown and not s.readonly and s.snapshot['snapshot_id']==sample['snapshot_id']
    # Mixed execution remains rejected before any dispatch.
    bad=copy.deepcopy(choice);bad['message']['tool_calls'][1]['function']=dict(name='gripper',arguments='{"command":"close"}')
    assert all(n=='invalid_batch' for _,n,_ in s.parse_calls(bad,s.snapshot,spatial=True))
    assert all(n=='invalid_batch' for _,n,_ in s.parse_calls(choice,None,spatial=True))
    print(json.dumps(dict(source=root.name,choice_sha256=hashlib.sha256((root/'42.response').read_bytes()).hexdigest(),source_packet=str(sample['source_index'])+'.npz',
        original=original,answers=answers,mixed_execution_rejected=True,missing_snapshot_rejected=True,
        model_generations=0,physical_steps=0,scope='Actual recorded native calls, candidate parser and real known-hand projection only. Derivative images NOT delivered to running Agent. No behavior or clearance claim.'),indent=2))

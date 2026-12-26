"""Scripted tool transport only. Reuse HIST1 setup without a policy or intervention."""
import json,sys
from time import monotonic_ns
from pathlib import Path
import numpy as np
from study import run
from .clip_local_service import Resident
from .history_join import Caller,OUT,TASKS
from .semantic_watch import SemanticWatch
from .continuation import UserInstruction
from .goal_windows import trace


class Fixture(UserInstruction,SemanticWatch):
    def begin(self,sim,hist,events):
        h=super().begin(sim,hist,events)
        (OUT/'run').write_text(sim.run.name)
        p=sim.run/'registration.json'
        meta=json.loads(p.read_bytes())
        meta.update(model='synthetic caller and resident CPU CLIPSeg',scoring='developer transport only')
        p.write_text(json.dumps(meta))
        return h

    def call(self,s,name,a,events):
        start=monotonic_ns()
        answer=super().call(s,name,a,events)
        with (OUT/'tools.jsonl').open('a') as f:
            print(json.dumps(dict(name=name,start=start,end=monotonic_ns(),time_s=s.d.time,
                             error=answer.get('error'))),file=f)
        return answer


class Driver(Caller):
    def advance(self,data):
        i=self.n
        self.n+=1
        messages=data['messages']
        def result(turn):
            row,=[json.loads(m['content']) for m in messages if m.get('tool_call_id')=='fix-'+str(turn)]
            assert not row.get('error'),row
            return row
        assert tuple(m['content'] for m in messages if m['role']=='user' and isinstance(m['content'],str))==TASKS[:1+(i>=7)]
        tool=None
        if i==0:tool,args='watch_camera',dict(views=['d415','d435'])
        elif i==1:
            self.ref=result(0)['reference']
            tool,args='watch_regions',dict(reference=self.ref,camera='d415',description='blue cube')
        elif i==2:
            self.key=result(1)['watch_id']
            tool,args='get_robot_snapshot',{}
        elif i==3:
            tool,args='prepare_grasp_preview',dict(snapshot_id=result(2)['snapshot_id'],view='d415',index=0)
        elif i==4:
            tool,args='execute_grasp_attempt',dict(preview_id=result(3)['options'][0]['preview_id'],after_operation=0)
        elif i==5:
            assert result(4)['status']=='completed'
            tool,args='read_region_watch',dict(watch_id=self.key)
        elif i==6:
            self.rows=result(5)['rows']
            assert self.rows
        elif i==7:tool,args='end_region_watch',dict(watch_id=self.key)
        elif i==8:
            assert result(7)['stopping']
            tool,args='stop_watch',dict(reference=self.ref)
        elif i==9:
            assert not result(8)['recording']
            self.row=next(x for x in self.rows if x['mode']=='after_attach' and x['components'] and x['capture_sim_s']>.45+1e-6)
            tool,args='read_semantic_regions',dict(query_id=self.row['query_id'])
        elif i==10:
            v=result(9)
            assert v['recency']['historical']
            tool,args='read_semantic_regions',dict(query_id=self.row['query_id'],
                region_id=v['result']['regions'][0]['region_id'],include_mask=True)
        elif i==11:
            assert result(10)['capture_relative']['state_id']==self.row['state_id']
            tool,args='read_watch_images',dict(reference=self.ref,revisions=[self.row['archive']['revision']])
        elif i==12:
            assert result(11)['frames'][0]['camera']=='d415'
            tool,args='read_region_watch',dict(watch_id=self.key,after=len(self.rows))
        elif i==13:assert result(12)['cursor']>=len(self.rows)
        else:raise AssertionError('unexpected turn')
        message=dict(role='assistant',content='fixture boundary')
        if tool:
            assert tool in {x['function']['name'] for x in data['tools']}
            message.update(content='',tool_calls=[dict(type='function',id='fix-'+str(i),
                function=dict(name=tool,arguments=json.dumps(args)))])
        return dict(profile=self.profile,synthetic='offline protocol only',capacity=4096,
                    usage=dict(prompt_tokens=5,completion_tokens=2,total_tokens=7),
                    choices=[dict(finish_reason='tool_calls' if tool else 'stop',message=message)])


if __name__=='__main__':
    with Resident(OUT/'professional-service',OUT.name,'cpu',port=int(sys.argv[1])) as client:
        try:
            with Fixture(task=TASKS[0],semantic_port=19152,predictor=client.predict) as policy:
                caller=Driver(policy.profile)
                root=run(OUT.name,model=caller,experiment=policy,limit=None,followup_tasks=TASKS[1:])
        finally:(OUT/'records.json').write_text(json.dumps(client.records,allow_nan=False))
    ev=json.loads((root/'events.json').read_bytes())
    assert ev['termination']=='stop' and caller.n==14
    rows=policy.readers[caller.key].read()
    assert not rows['active'] and not rows['error'] and len(client.records)==rows['cursor']
    action,=[x for x in map(json.loads,(OUT/'tools.jsonl').read_bytes().splitlines()) if x['name']=='execute_grasp_attempt']
    overlap=[x['query_id'] for x in caller.rows if action['start']<x['capture_ns']<=x['published_ns']<=
             x['inference_start_ns']<=x['inference_end_ns']<=x['available_ns']<action['end']]
    baseline=Path('runs/17d6dca97099416dbe196699ef623527')
    with np.load(root/'physics.npz') as a,np.load(baseline/'physics.npz') as b:
        same={k:np.array_equal(a[k],b[k]) for k in b.files}
    same['contacts']=(root/'contacts.json').read_bytes()==(baseline/'contacts.json').read_bytes()
    report=dict(trace=trace(root),final=rows,overlap=overlap,delivered=len(caller.rows),selected=caller.row,same=same)
    (OUT/'result.json').write_text(json.dumps(report,allow_nan=False))
    print(root.name,len(overlap),len(caller.rows),same,flush=True)
    assert all(same.values()) and caller.row['query_id'] in overlap

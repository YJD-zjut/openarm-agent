"""Developer transport witness. No policy model or hidden goal in the driver."""
import json
import os
from pathlib import Path
import traceback

from study import run
from .cross_view import CrossView
from .continuation import UserInstruction
from .goal_windows import trace

OUT=Path(os.environ['R04_OUTPUT'])
TASKS=('Developer fixture: record two cameras during one protected attempt.',
       'Developer fixture: review an earlier scene and cross-check recorded views.')


class Probe(UserInstruction,CrossView):
    def begin(self,sim,hist,events):
        history=super().begin(sim,hist,events)
        (OUT/'run').write_text(sim.run.name)
        path=sim.run/'registration.json'
        data=json.loads(path.read_bytes())
        data.update(model='synthetic caller, local CLIPSeg only',scoring='developer transport witness only')
        path.write_text(json.dumps(data))
        return history


class Caller:
    def __init__(self,profile):
        self.profile=profile
        self.n=0

    def __call__(self,data):
        try:return self.advance(data)
        except Exception:
            traceback.print_exc()
            raise

    def advance(self,data):
        i=self.n
        self.n+=1
        messages=data['messages']
        tools={r['function']['name'] for r in data['tools']}
        assert tuple(m['content'] for m in messages if m['role']=='user' and isinstance(m['content'],str))==TASKS[:1+(i>=5)]
        def result(turn):
            row,=[json.loads(m['content']) for m in messages if m.get('tool_call_id')=='fix-'+str(turn)]
            assert not row.get('error'),row
            return row
        def address(camera):
            return dict(camera=camera,source_kind='recorded_view',reference=self.ref,
                        revision=self.selected[camera]['revision'])
        tool=None
        if i==0:tool,args='watch_camera',dict(views=['d415','d435'])
        elif i==1:
            self.ref=result(0)['reference']
            tool,args='get_robot_snapshot',{}
        elif i==2:
            tool,args='prepare_grasp_preview',dict(snapshot_id=result(1)['snapshot_id'],view='d415',index=0)
        elif i==3:
            opt=result(2)['options'][0]
            tool,args='execute_grasp_attempt',dict(preview_id=opt['preview_id'],after_operation=0)
        elif i==4:assert result(3)['status']=='completed'
        elif i==5:tool,args='stop_watch',dict(reference=self.ref)
        elif i==6:
            assert result(5)['recording'] is False
            tool,args='read_watch',dict(reference=self.ref,after=0)
        elif i==7:
            events=result(6)['events']
            # Choose by archive order only, without evaluator or object positions.
            times=sorted({e['time_s'] for e in events})
            self.t=times[len(times)//2]
            self.selected={e['camera']:e for e in events if e['time_s']==self.t}
            assert len({e['state_id'] for e in self.selected.values()})==1
            tool,args='read_watch_images',dict(reference=self.ref,revisions=[self.selected[k]['revision'] for k in ('d435','d415')])
        elif i==8:
            assert [r['camera'] for r in result(7)['frames']]==['d435','d415']
            tool,args='observation_window',dict(start_s=self.t,end_s=self.t,source_kind='recorded_view',include_images=True)
        elif i==9:
            assert result(8)['image_count']==2
            tool,args='segment_evidence',dict(address('d415'),description='blue cube')
        elif i==10:
            prior=result(9)
            assert prior['recency']['historical']
            tool,args='project_region_to_view',dict(address('d435'),query_id=prior['query_id'],
                region_id=prior['result']['regions'][0]['region_id'])
        elif i==11:
            assert result(10)['recency']['historical']
            tool,args='read_watch',dict(reference=self.ref,after=result(6)['cursor'])
        elif i==12:
            assert result(11)['events']==[] and result(11)['cursor']==result(6)['cursor']
        else:raise AssertionError('unexpected turn')
        message=dict(role='assistant',content='developer fixture boundary')
        if tool:
            assert tool in tools,tool
            message.update(content='',tool_calls=[dict(type='function',id='fix-'+str(i),
                function=dict(name=tool,arguments=json.dumps(args)))])
        return dict(profile=self.profile,synthetic='offline protocol only',capacity=4096,
                    usage=dict(prompt_tokens=5,completion_tokens=2,total_tokens=7),
                    choices=[dict(finish_reason='tool_calls' if tool else 'stop',message=message)])


if __name__=='__main__':
    policy=Probe(task=TASKS[0],semantic_port=19152)
    caller=Caller(policy.profile)
    root=run(OUT.name,model=caller,experiment=policy,limit=None,followup_tasks=TASKS[1:])
    ev=json.loads((root/'events.json').read_bytes())
    ops=json.loads((root/'operations.json').read_bytes())
    print(root.name,ev['termination'],len(ops),caller.n,flush=True)
    assert ev['termination']=='stop' and len(ops)==1 and caller.n==13
    t=trace(root)
    assert [r['goal'] for r in t['turns']]==[0]*5+[1]*8
    (OUT/'trace.json').write_text(json.dumps(t,indent=2))

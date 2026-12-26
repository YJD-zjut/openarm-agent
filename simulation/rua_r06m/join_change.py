"""Two synthetic instructions through study.run. No policy model, score or automatic retry."""
from pathlib import Path
import json, os, traceback
from study import run
from .local_regions import LocalRegions
from .continuation import UserInstruction
from .goal_windows import trace

OUT=Path(os.environ['R04_OUTPUT'])
TASKS=('Developer fixture: record a region and perform the protected preview.',
       'Developer followup: compare a new visible region to the earlier one.')


class Probe(UserInstruction,LocalRegions):
    def begin(self,sim,hist,events):
        h=super().begin(sim,hist,events)
        (OUT/'run').write_text(sim.run.name)
        path=sim.run/'registration.json'
        reg=json.loads(path.read_bytes())
        reg.update(model='synthetic transport only, no decision inference',scoring='developer witness only')
        path.write_text(json.dumps(reg))
        return h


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
        n=self.n
        self.n+=1
        h=data['messages']
        assert tuple(m['content'] for m in h if m['role']=='user' and isinstance(m['content'],str))==TASKS[:1+(n>=5)]
        tools={t['function']['name'] for t in data['tools']}
        assert 'compare_visible_regions' in tools and 'max_tokens' not in data
        def result(turn):
            reply,=[json.loads(m['content']) for m in h if m.get('tool_call_id')==f'fixture-{turn}']
            assert 'error' not in reply,reply
            return reply
        name=None
        if n in (0,5):name,args='get_robot_snapshot',{}
        elif n in (1,6):
            sid=result(n-1)['snapshot_id']
            if n==1:self.first=sid
            name,args='segment_evidence',dict(snapshot_id=sid,camera='d415',source_kind='snapshot',description='blue cube')
        elif n==2:
            before=result(1)
            self.key=before['query_id']
            self.region,=before['result']['regions']
            name,args='prepare_grasp_preview',dict(snapshot_id=self.first,view='d415',index=0)
        elif n==3:
            opt=result(2)['options'][0]
            name,args='execute_grasp_attempt',dict(preview_id=opt['preview_id'],after_operation=0)
        elif n==4:assert result(3)['status']=='completed'
        elif n==7:
            after=result(6)
            region,=after['result']['regions']
            name,args='compare_visible_regions',dict(first_query_id=self.key,first_region_id=self.region['region_id'],
                second_query_id=after['query_id'],second_region_id=region['region_id'])
        elif n==8:
            answer=result(7)
            assert answer['first_recency']['historical'] and answer['second_recency']['same_sim_time']
            assert answer['comparison']['same_object'] is None and answer['comparison']['load_transfer'] is None
            assert not answer['executed'] and not answer['dispatched']
            (OUT/'comparison.json').write_text(json.dumps(answer,indent=2))
        else:raise AssertionError('unexpected fixture turn')
        msg=dict(role='assistant',content='developer fixture boundary')
        if name:
            assert name in tools
            msg.update(content='',tool_calls=[dict(type='function',id=f'fixture-{n}',function=dict(name=name,arguments=json.dumps(args)))])
        return dict(profile=self.profile,synthetic='offline protocol only',capacity=4096,
            usage=dict(prompt_tokens=5,completion_tokens=2,total_tokens=7),
            choices=[dict(finish_reason='tool_calls' if name else 'stop',message=msg)])


if __name__=='__main__':
    policy=Probe(task=TASKS[0],semantic_port=19152)
    caller=Caller(policy.profile)
    root=run(OUT.name,model=caller,experiment=policy,limit=None,followup_tasks=TASKS[1:])
    event=json.loads((root/'events.json').read_bytes())
    ops=json.loads((root/'operations.json').read_bytes())
    print(root.name,event['termination'],len(ops),caller.n,flush=True)
    assert event['termination']=='stop' and len(ops)==1 and caller.n==9
    t=trace(root)
    assert [r['goal'] for r in t['turns']]==[0]*5+[1]*4
    (OUT/'trace.json').write_text(json.dumps(t,indent=2))

"""Use real protected developer motion and actual next request, no model policy."""
from .watch_witness import Fixture,Driver,OUT,TASKS,Resident,run
import json,sys
from pathlib import Path
import numpy as np


class ContextDriver(Driver):
    def advance(self,data):
        turn=self.n
        result=super().advance(data)
        if turn in (1,5,12):
            fn=result['choices'][0]['message']['tool_calls'][0]['function']
            args=json.loads(fn['arguments'])
            if turn==1:args['motion_context']=True
            else:args['motion_after']=0 if turn==5 else self.cursor
            fn['arguments']=json.dumps(args)
        if turn in (6,13):
            msg,=[m for m in data['messages'] if m.get('tool_call_id')=='fix-'+str(turn-1)]
            ctx=json.loads(msg['content'])['motion_context']
            assert not ctx['error']
            self.cursor=ctx['cursor']
        return result


with Resident(OUT/'professional-service',OUT.name,'cpu',port=int(sys.argv[1])) as client:
    with Fixture(task=TASKS[0],semantic_port=19152,predictor=client.predict) as policy:
        caller=ContextDriver(policy.profile)
        root=run(OUT.name,model=caller,experiment=policy,limit=None,followup_tasks=TASKS[1:])
ctx=policy.contexts[caller.key]
assert not ctx.consumer.error,ctx.consumer.error
responses=json.loads((root/'events.json').read_bytes())
assert responses['termination']=='stop' and all(c['schema'] for c in responses['calls'])
chunks=[]
for turn in (6,13):
    w=json.loads((root/f'{turn}.request.json').read_bytes())
    msg,=[m for m in w['messages'] if m.get('tool_call_id')=='fix-'+str(turn-1)]
    chunks.extend(json.loads(msg['content'])['motion_context']['rows'])
assert chunks==ctx.rows[:caller.cursor]
op,=[e for e in map(json.loads,(OUT/'tools.jsonl').read_bytes().splitlines()) if e['name']=='execute_grasp_attempt']
interval=[r for r in chunks if op['start']<r['as_of_ns']<op['end']]
baseline=Path('runs/3a077e9863bf4e04aac2c0d9e3762ee8')
with np.load(root/'physics.npz') as a,np.load(baseline/'physics.npz') as b:
    same={k:np.array_equal(a[k],b[k]) for k in b.files}
same['contacts']=(root/'contacts.json').read_bytes()==(baseline/'contacts.json').read_bytes()
r=dict(run=root.name,watch=caller.key,total=len(ctx.rows),delivered=len(chunks),prepared_during=len(interval),
       advanced=sum(row['newer_frame'] for row in interval),same=same)
print(r,flush=True)
(OUT/'result.json').write_text(json.dumps(r))
assert all(same.values())

"""Real isolated simulator and CPU professional model, scripted tool selection."""
from .watch_witness import Fixture, Driver, TASKS, OUT, Resident, run
from .motion_read import Consumer
from time import monotonic_ns
from pathlib import Path
import json,sys
import numpy as np


class Capture(Fixture):
    consumer=None
    def call(self,s,name,a,events):
        answer=super().call(s,name,a,events)
        if name=='watch_regions' and 'watch_id' in answer:
            def save(data):
                # The sink only sees a detached packet. Record wall time after serialization.
                line=json.dumps(data,allow_nan=False)
                with (OUT/'packets.jsonl').open('a') as f:
                    print(line,file=f)
                with (OUT/'saved.jsonl').open('a') as f:
                    print(json.dumps([data['cursor'],monotonic_ns()]),file=f)
            self.consumer=Consumer(self.readers[answer['watch_id']],save)
        return answer

    def __exit__(self,*args):
        super().__exit__(*args)
        if self.consumer:
            self.consumer.thread.join()
            (OUT/'consumer.json').write_text(json.dumps(dict(cursor=self.consumer.cursor,error=self.consumer.error)))


if __name__=='__main__':
    with Resident(OUT/'professional-service',OUT.name,'cpu',port=int(sys.argv[1])) as client:
        try:
            with Capture(task=TASKS[0],semantic_port=19152,predictor=client.predict) as policy:
                caller=Driver(policy.profile)
                root=run(OUT.name,model=caller,experiment=policy,limit=None,followup_tasks=TASKS[1:])
        finally:(OUT/'records.json').write_text(json.dumps(client.records,allow_nan=False))
    assert not policy.consumer.error,policy.consumer.error
    def lines(name):return list(map(json.loads,(OUT/name).read_bytes().splitlines()))
    act,=[t for t in lines('tools.jsonl') if t['name']=='execute_grasp_attempt']
    rows=policy.readers[caller.key].read()['rows']
    assert len(rows)==len(client.records)==policy.consumer.cursor
    overlaps=[]
    for i,(packet,(seq,end),row) in enumerate(zip(lines('packets.jsonl'),lines('saved.jsonl'),rows,strict=True),1):
        assert seq==packet['cursor']==i and row==packet['source']
        assert row['available_ns']<=packet['read_ns']<=packet['prepared_ns']<=end
        if act['start']<row['capture_ns']<end<act['end']:overlaps.append(seq)
    base=Path('runs/46617b63b7ed49da89f14360ead15b63')
    with np.load(root/'physics.npz') as a,np.load(base/'physics.npz') as b:
        same={k:np.array_equal(a[k],b[k]) for k in b.files}
    same['contacts']=(root/'contacts.json').read_bytes()==(base/'contacts.json').read_bytes()
    report=dict(run=root.name,count=len(rows),during=overlaps,same=same,synthetic_driver=True)
    (OUT/'result.json').write_text(json.dumps(report,indent=2))
    print(report,flush=True)
    assert all(same.values())

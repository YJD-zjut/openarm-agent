"""Developer observation probe. No command, execution permission or truth in reviewer."""
import json
from pathlib import Path
from time import monotonic_ns
import os

from rua_r06m.autonomous import PreviewRelocate
from rua_r06m.review import Review
from rua_r06m.stream_reader import Reader
from rua_r05m.views_trial import build_client

def main():
    out=Path(os.environ['R04_OUTPUT'])
    model=build_client('R05M-M05-R06LIVE1',19157,out/'deployment.json',out/'requests')
    policy=PreviewRelocate(semantic_port=19156)
    sim=policy.sim_class(policy.setup()[0])
    print('run',sim.run,flush=True)
    review=Review(model,out/'review')
    reader=Reader(sim.run)
    original=sim.publish
    pending=[]
    def publish(event):
        original(event)
        if review.future is not None or not sim.ops:
            return
        pending.append(reader.receive(event))
        if len(pending)==2:
            review.submit(sim.run,pending,'请依据这两张同刻图像，描述右夹爪和蓝色方块的相对关系。证据不足时说明不确定之处。')
    try:
        policy.started(sim)
        sim.get_robot_snapshot()
        option,=sim.preview(sim.snap,'d415',0)['options']
        sim.publish=publish
        sim.watch_cameras(['d415','d435'])
        start=monotonic_ns()
        result=sim.dispatch('execute_grasp_attempt',preview_id=option['preview_id'],after_operation=0)
        end=monotonic_ns()
        at_end=review.poll()
        record=dict(run=sim.run.name,status=result['status'],start_ns=start,end_ns=end,
                    poll_at_return=at_end is not None,sim_s=sim.d.time,ops=len(sim.ops))
        (out/'operation.json').write_text(json.dumps(record,indent=2))
    finally:
        sim.close()
        reply=review.close()
    assert reply is not None
    record.update(review_status=reply['status'],ready_minus_end_s=(reply['ready_ns']-end)/1e9,
                  request_id=reply.get('request_id'),dispatched_from_review=False)
    (out/'timeline.json').write_text(json.dumps(record,indent=2))
    print(record,flush=True)

if __name__=='__main__':main()

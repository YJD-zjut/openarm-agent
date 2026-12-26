"""Compare actual recorded event currentness with downstream interpretation at read time."""
from pathlib import Path
from types import SimpleNamespace
import json,os,inspect
from .local_regions import source,recency
from .cross_view import CrossView

out=Path(os.environ['R04_OUTPUT'])
run=Path('runs')/(out.parent/'M05-R06HIST1'/'run').read_text()
events=json.loads((run/'events.json').read_bytes())
calls={c['i']:c['result'] for c in events['calls']}
reference=calls[0]['reference']
rows=calls[6]['events']
sub=SimpleNamespace(log=rows,latest={e['camera']:e for e in rows})
sim=SimpleNamespace(run=run,stream_dir=run/'stream',snap=None,stream=None,
    subscriptions={reference:sub},d=SimpleNamespace(time=events['sim_s']),ops=[])
tool=CrossView(semantic_port=19156)
new='archive' in inspect.signature(recency).parameters
mismatch=[]
for row in rows:
    obs,address=source(sim,source_kind='recorded_view',reference=reference,
                       camera=row['camera'],revision=row['revision'])
    result=recency(sim,obs,address) if new else recency(sim,obs)
    assert result['action_authorization'] is None
    if result['historical']!=row['historical']:
        mismatch.append(dict(revision=row['revision'],time_s=row['time_s'],camera=row['camera'],
            invalidated_by=row['invalidated_by'],stream_historical=row['historical'],region=result))

query=calls[9]['query_id']
read=tool.call(sim,'read_semantic_regions',dict(query_id=query),[])
assert read['recency']['historical']
assert not sim.ops
report=dict(run=run.name,explicit_address=new,rows=len(rows),mismatch=mismatch)
if new:
    assert not mismatch
    assert read['recency']['reference']==reference
    assert result['same_sim_time'] and result['invalidated_by']=='subscription_ended'
    # Same time with and without supersession, on isolated copies.
    sub.log=list(rows)
    sub.log[-1]=dict(rows[-1],invalidated_by=None)
    sub.latest[obs.identity.camera]=sub.log[-1]
    current=recency(sim,obs,address)
    assert current['historical'] is False and current['same_sim_time']
    sub.latest[obs.identity.camera]=dict(sub.log[-1],revision=1000)
    assert recency(sim,obs,address)['historical'] is True
    try:recency(sim,obs,dict(address,revision=rows[-2]['revision']))
    except ValueError:pass
    else:raise AssertionError('foreign camera accepted')
    del sub.latest
    assert recency(sim,obs,address)['historical'] is None
    report.update(current=current,actual_end=result,controls=4)
(out/'result.json').write_text(json.dumps(report,indent=2))
print(len(rows),len(mismatch),new)

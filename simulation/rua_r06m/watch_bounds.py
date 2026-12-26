"""Read-only timestamp bounds. Single reader appends before its next inference."""
from pathlib import Path
from hashlib import sha256
import os,json,math
out=Path(os.environ['R04_OUTPUT'])
job=out.parent/'M05-R06SWATCH3'
root=Path('runs')/(job/'run').read_text()
manifest=json.loads((out.parent/'I01-R06SWAUD1/sha.json').read_bytes())
def load(name,lines=False):
    raw=(root/name).read_bytes()
    assert sha256(raw).hexdigest()==manifest[name]
    return list(map(json.loads,raw.splitlines())) if lines else json.loads(raw)
frames=load('stream.jsonl',True)
calls={x['i']:x['result'] for x in load('events.json')['calls']}
traces=load(calls[1]['watch_id']+'.semantic.jsonl',True)
returns=[e for e in traces if e['kind']=='returned']
assert traces[-1]['kind']=='end' and traces[-1]['completed']==len(returns)
tools=list(map(json.loads,(job/'tools.jsonl').read_bytes().splitlines()))
action=tools[4]
assert action['name']=='execute_grasp_attempt'
received={}
reads=[t for t in tools if t['name']=='read_region_watch']
for turn,tool in zip((5,12),reads,strict=True):
    assert tool['name']=='read_region_watch' and tool['start']>action['end']
    echo,=[m for m in load(str(turn+1)+'.request.json')['messages'] if m.get('tool_call_id')=='fix-'+str(turn)]
    assert json.loads(echo['content'])==calls[turn]
    for row in calls[turn]['rows']:
        assert row['query_id'] not in received
        received[row['query_id']]=(turn,tool,row)
assert len(received)==len(returns)
rows=[]
for i,event in enumerate(returns):
    row=event['outcome']
    turn,read,copy=received[row['query_id']]
    assert row==copy
    frame=frames[row['archive']['revision']-1]
    assert frame['state_id']==row['state_id'] and frame['captured_ns']==row['capture_ns']
    lower=event['ns']
    upper=min(read['end'],returns[i+1]['outcome']['inference_start_ns']
              if i+1<len(returns) else traces[-1]['ns'])
    assert row['available_ns']<=lower<=upper
    later=[v for v in frames if upper<v['captured_ns']<action['end']]
    rows.append(dict(revision=frame['revision'],query=row['query_id'],read_turn=turn,
        append_lower_ns=lower,append_upper_ns=upper,
        captured_then_listed_in_action=action['start']<frame['captured_ns']<=upper<action['end'],
        remaining_instants=len(set(v['time_s'] for v in later)),
        max_sampled_tcp_change_m=max((math.dist(v['tcp_m'],frame['tcp_m']) for v in later),default=None),
        age_at_read_sim_s=read['time_s']-frame['time_s'],
        age_at_read_wall_s=[(read[k]-frame['captured_ns'])/1e9 for k in ('start','end')]))
report=dict(run=root.name,rows=rows,tools_sha256=sha256((job/'tools.jsonl').read_bytes()).hexdigest())
(out/'result.json').write_text(json.dumps(report,indent=2))
print(len(rows),sum(r['captured_then_listed_in_action'] for r in rows),
      sum(r['captured_then_listed_in_action'] and r['remaining_instants']>0 for r in rows))
for k in ('age_at_read_sim_s','age_at_read_wall_s','max_sampled_tcp_change_m'):
    values=[r[k] for r in rows if r[k] is not None]
    print(k,min(values),max(values))

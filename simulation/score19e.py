"""Development suffix only. Does not replace the strict historical score."""
import json,sys,hashlib,math
from pathlib import Path
for file in sys.argv[1:]:
    a=json.loads(Path(file).read_text().split('MROW ')[1])
    assert a['key']=='P8'
    track=a['track']
    def last(end):
        rows=track[end-14:end-9]
        assert len(rows)==5 and rows[-1]['step']==end
        return rows
    actions=a['actions']
    start=actions[1]['steps']
    assert start==168 and actions[0]['steps']==96
    assert all(t['rise']['basket_1']>50 for t in last(96))
    moves=actions[2:]
    lift=0
    held=False
    rise={}
    if moves:
        g=moves[0]
        rows=last(g['steps'])
        lift=g['lift']
        rise=rows[-1]['rise']
        held=g['completed'] and all(r['jaw'] and r['lift']>50 and 'floor' not in r['other'] for r in rows)
    other=max(t['other_up'] for t in track if t['step']>=start)
    finish=last(a['steps'])
    drift=max(math.dist(t['xyz'][:3],finish[-1]['xyz'][:3]) for t in finish)*1000
    ok=False
    if len(moves)==2:
        x=moves[-1]
        p=Path(file).parent/'simulation/runs'/a['run']
        assert hashlib.sha256((p/'evaluation/trace.jsonl').read_bytes()).hexdigest()==a['trace_sha']
        after=json.loads((p/'events.json').read_text())['calls'][-1]['result']['after']
        ok=held and other<10 and x['completed'] and x['open_index'] is not None and x['clear_mm']>80 and after['opening_m']>.07 and drift<3 and all(t['basket'] and t['official'] and not t['jaw'] for t in finish)
    print(json.dumps(dict(case=Path(file).stem,run=a['run'],steps=a['steps'],lift=lift,rise=rise,
          end_predicate=a['official'],suffix=ok,other_up=other,final_drift_mm=drift,
          strict=False,trace=a['trace_sha'])))

import json,pathlib
R=pathlib.Path('runs')
for line in list(open('../../eval.log'))+list(open('../../extra.log')):
 if not line.startswith('MROW '):continue
 z=json.loads(line[5:]);p=R/z['run'];v=json.loads((p/'events.json').read_text())
 def trace(p):return (p/'evaluation/trace.jsonl').read_bytes().splitlines()
 t=trace(p);ref=trace(R/v['source'])
 assert t[:10]==ref[:10]
 if z['mode']=='GA':assert t==ref[:len(t)]
 a=(z['actions'] or [{}])[0];r=v['calls'][1]['result'] if len(v['calls'])>1 else {}
 print(z['mode'],z['key'],v['ordinal'],v['blocks'],v['match'],len(r.get('preview',{}).get('options',[])),len(t),a.get('eligible_lift'),a.get('lift'),a.get('reason'),z['track'][-1]['gripped'])

from pathlib import Path
import json,hashlib
def read(p):return json.loads(p.read_text())
def run(m):
 r=Path('lab/simulation/runs')
 return r/read(r/(m+'18f')/'U3/run.json')['run']
def trace(d):return (d/'evaluation/trace.jsonl').read_bytes().splitlines()
for l in open('d38/paired.log'):
 if not l.startswith('MROW '):continue
 z=json.loads(l[5:])
 m=z['mode'];d=run(m);src=run(m[1:]);t=trace(d)
 e=read(d/'events.json')
 assert e['termination'] in ['budget','safety_stop']
 old=trace(src)
 b=z['actions'][0]['steps']
 a=json.loads((src/'route.jsonl').read_text())
 r=json.loads((d/'route.jsonl').read_text())
 assert a['start']==r['start'] and a['end']==r['end']
 assert r['via']==(a['via'] if m[0]=='L' else a['via'][-1:])
 n=230 if m[0]=='L' else b
 assert old[:n]==t[:n] and len(t)>=n
 assert t==trace(Path('d38/attempt1')/m)
 stats=z['actions'][-1]
 dr={name:round(max(x['disturb_mm'][name] for x in z['track']),3) for name in z['track'][0]['disturb_mm']}
 print(json.dumps(dict(mode=m,source=src.name,run=d.name,held=b,release=b+stats['open_index']+1 if stats['open_index']!=None else None,steps=len(t),reason=stats['reason'],placed=stats['placed'],clear=stats['clear_mm'],official=z['official'],max_non_target_mm=dr,wall=e['wall_s'])))

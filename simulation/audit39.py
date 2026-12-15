from pathlib import Path as P
import json
def read(p):return json.loads(p.read_text())
def trace(d):return (d/'trace.jsonl').read_bytes().splitlines()
data={}
for l in open('d39/paired.log'):
 if l.startswith('MROW '):
  x=json.loads(l[5:]);data[x['key'],x['mode']]=x
assert len(data)==10
for (k,m),x in data.items():
 d=P('lab/simulation/runs')/x['run']
 src=P('d39/source')/k
 z=read(d/'events.json')
 t=trace(d/'evaluation')
 before=trace(src)
 r=read(d/'route.jsonl')
 od=d.parent/data[k,'NO']['run']
 a=read(od/'route.jsonl')
 original=read(src/'route.jsonl')
 matched=trace(od/'evaluation')==before
 offset_mm=round(sum((i-j)**2 for i,j in zip(original['end'],a['end']))**.5*1000,4)
 b=x['actions'][0]['steps']
 active=len(a['via'])==2 and a['via'][-1][2]>=a['start'][2]
 assert a['end']==r['end'] and a['start']==r['start']
 assert r['via']==(a['via'][-1:] if active and m=='NM' else a['via'])
 assert t[:b]==before[:b]
 if not active:assert t==trace(od/'evaluation')
 dr={name:round(max(v['disturb_mm'][name] for v in x['track']),4) for name in x['track'][0]['disturb_mm']}
 p=x['actions'][-1]
 print(json.dumps(dict(historical_match=matched,offset_mm=offset_mm,mode=m,key=k,run=d.name,active=active,steps=len(t),held=x['actions'][0]['eligible_lift'],placed=p.get('placed'),official=x['official'],stop=p['reason'],max_mm=dr,seconds=z['wall_s'])))

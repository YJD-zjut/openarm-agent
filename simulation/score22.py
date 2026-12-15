"""From isolated census/a21, after unpacking A2.1 and additional Z records."""
from index20a2 import *
for a in map(json.loads,open('release/scores.jsonl')):
 k=a['key']; x=a['none']['first']
 assert x['count']==3
 row=[None]*3
 row[x['rank']]=x['effect']
 row[a['low']['first']['rank']]=a['detail']['effect']
 events=read(R/a['none']['run']/'events.json')
 options=next(g for c in events['calls'] if (g:=c['result'].get('preview',c['result']).get('options')) and any(v['preview_id']==x['choice'] for v in g))
 for f in P().glob('Z?'+k+'.audit'):
  b=audit(f);m=read(R/(b['mode']+'18f')/k/'fork.json')
  i=m['rank']
  assert row[i] is None and m['donor']==a['none']['run'] and options[i]['preview_id']==m['choice']
  row[i]=dict(b['actions'][0],run=b['run'],trace=b['trace_sha'])
 assert all(row)
 centre=min(range(3),key=lambda j:math.dist(options[j]['contact_m'][:2],x['xy']))
 print(json.dumps(dict(key=k,first=x['rank'],nearest=centre,options=options,effects=row,training_allowed=False)))

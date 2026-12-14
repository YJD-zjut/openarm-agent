"""Compare actual suffix inputs independent of ephemeral ids; report cost including forks."""
from summarize18n import *
import re,hashlib
def norm(x):
 ids={}
 def alias(match):return ids.setdefault(match[0],'id'+str(len(ids)))
 return re.sub('[0-9a-f]{32}|surface_[0-9a-f]{12}',alias,json.dumps(x,ensure_ascii=False))
def request(s):
 f=R/s['run'];fork=read(R/(s['mode']+'18f')/s['key']/'fork.json')
 return read(f/(str(fork['turn']+1)+'.request.json'))
rows=list(map(json.loads,(D/'summary.jsonl').read_text().splitlines()))
for a in rows:
 if not a['mode'].startswith('N1'):continue
 b,=[b for b in rows if b['mode']=='N2'+a['mode'][2:] and b['key']==a['key']]
 print('pair',a['mode'][2:]+a['key'],a['review'],b['review'],norm(request(a))==norm(request(b)))
for m in ['q','g']:
 xs=[read(f) for f in D.glob('M???'+m+'.received.json')]
 assert len(xs)==4
 print(m,'review',len(xs),sum(z['response']['usage']['total_tokens'] for z in xs),round(sum(z['s'] for z in xs),2))
for m in ['N1','N2','ND']:
 ys=[s for s in rows if s['mode'].startswith(m)]
 print(m,'req,tok,s',*[round(sum(x[k] for x in ys),2) for k in ['requests','tokens','seconds']])
xs=[read(f) for a in rows if a['mode'].startswith('N') for f in (R/a['run']).glob('cloud*.received.json')]
print('remote actor all attempts,valid,tokens,s',len(xs),sum(z['status']==200 for z in xs),sum(z['response']['usage']['total_tokens'] for z in xs if z['status']==200),round(sum(z['s'] for z in xs),2))
for x in rows:
 if x['mode'].startswith('N') and x['mode']!='ND':
  assert x['end']<=230
  print(x['mode'],x['key'],x['step'],x['end'],x['basket'],x['jaw'],str(x['final'])[-90:].replace('\n',' '))

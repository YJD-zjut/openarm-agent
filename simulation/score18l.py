"""Physically verified outcomes, NOT direct policy labels. Never import in policy."""
from geometry18k import *
import hashlib,collections
R=Path('../../v18l')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(s):return [json.loads(x) for x in (R/s).read_text().splitlines()]
contact={x['key']:x for x in rows('contact.jsonl')}
def metrics(x):
 return dict(n=len(x),correct=sum(a['correct'] for a in x),false_success=sum(a['decision']=='confirm' and not a['success'] for a in x),false_failure=sum(a['decision']=='recover' and a['success'] for a in x),recheck=sum(a['decision']=='recheck' for a in x),invalid=sum(a['decision'] not in ('recheck','confirm','recover') for a in x),tokens=sum(a['tokens'] for a in x),seconds=round(sum(a['seconds'] for a in x),2))
labels=[];screen=[]
for a in rows('audit.jsonl'):
 k=a['key'];d=R/'decisions'/k;c=contact[k]
 fingers=['gripper' in str(v) for v in c['contact']]
 assert c['official'][-1]==a['official']
 blocked=not a['opened'] or any(fingers) or not a['steady'] or a['status']!='motion_completed'
 assert d.exists()!=blocked
 row=dict(key=k,layout=a['layout'],partition='development',trace_sha256=sha(Path('runs')/a['run']/'evaluation/trace.jsonl'),official=a['official'],opened=a['opened'],finger_last5=fingers,steady=a['steady'],reference=c['reference'],scope='interrupted' if blocked else 'outcome_review',train=False)
 screen.append(row)
 if blocked:continue
 target='confirm' if a['official'] else 'recover'
 def add(arm,v,req=None):
  if isinstance(v,str):answer=v;tokens=0;seconds=0;model='rule'
  else:
   res=v['response'];answer=res['choices'][0]['message']['content'].strip()
   tokens=res['usage']['total_tokens'];seconds=v.get('s',v.get('seconds'));model=res['model']
  labels.append(dict(key=k,layout=a['layout'],arm=arm,model=model,decision=answer,success=a['official'],correct=answer==target,tokens=tokens,seconds=seconds,input_sha256=sha(req) if req else None,train=False))
 add('rule',rule(read(d/'proxy.json')))
 for arm in ('q0','q1','g0','g1'):
  f=d/(arm+'.response.json')
  if f.exists():add(arm,read(f),d/(arm+'.request.json'))
 for v in ('confirm','recover','unknown'):
  p=R/'prior'/(k+'-'+v+'.response.json')
  if p.exists():add('prior_'+v,read(p),p.with_name(p.name.replace('response','request')))
 if a['group'] in ['JB','JC']:
  req=d/'q0.request.json'
  assert sha(req)==sha(R.parent/'v18k/natural'/(k+'.request.json'))
  add('K',read(R.parent/'v18k/natural'/(k+'.response.json')),req)
  for i in range(2):
   r=read(R/'repeats'/f'{k}-{i}.json');assert r['request_sha256']==sha(req)
   add('repeat'+str(i),r,req)
for n,x in [('screen',screen),('decisions_scored',labels)]:
 (R/(n+'.jsonl')).write_text(''.join(json.dumps(v)+'\n' for v in x))
for arm in sorted(set(x['arm'] for x in labels)):
 print(arm,metrics([x for x in labels if x['arm']==arm]))
for k in sorted(set(x['key'] for x in labels)):
 print(k,' '.join(x['arm']+'='+x['decision'] for x in labels if x['key']==k))

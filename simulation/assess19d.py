from assess18o import *
B=D.parent/'v19d'
reviews=lines(B/'reviews.jsonl');assert len(reviews)==56
rows=data(B/'evaluation')
index={};report=[]
for a in rows:
 k,m=a['key'],a['mode'];p=run(m,k);e=read(p/'events.json')
 assert p.name==a['run'] and e['termination']!='exception'
 r=e['requests'];advice=None;actual=[u for u in r if u['usage']]
 if m!='QA':
  branch=read(R/(m+'18f')/k/'fork.json')
  n=branch['turn']+1;advice=branch['review']
  assert all(not u['usage'] for u in r[:n])
  r=read(run('QA',k)/'events.json')['requests'][:n]+r[n:]
  if advice:
   msg=read(p/f'{n}.request.json')['messages']
   assert 'independent_visual_review' in json.dumps(msg)
   index[k,advice,m in ('DX','DG')]=m
 hist=read(p/'history.json')
 target={'P':'chocolate_pudding_1','J':'orange_juice_1'}[k[0]]
 lifts=[held(a,g) for g in a['actions'] if g['tool']=='execute_grasp_attempt']
 wrong=any(o!=target for g in lifts for o in g)
 strict=bool(a['actions'] and a['actions'][-1].get('placed') and not wrong)
 report.append(dict(mode=m,key=k,run=p.name,advice=advice,lifts=lifts,terminal=a['official'],strict=strict,steps=a['steps'],termination=e['termination'],tools=[c['tool'] for c in e['calls']],answer=hist[-1]['content'] if hist[-1]['role']=='assistant' else None,cost=cost(r),actual=cost(actual),wall=e['wall_s']))
 print(m,k,advice,lifts,strict,a['official'],a['steps'],e['termination'],cost(r))
(B/'summary.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in report))
for mode in ('QA','DZ','DD','DN','DT','DX'):
 g=[];secs=0
 for k in ('P7','P8','J7','J8'):
  if mode=='DX' and k[0]!='J':continue
  src=mode
  if mode not in ('QA','DZ'):
   v,=[x for x in reviews if x['k']==k and x['mode']==('CT' if mode=='DX' else mode) and not x['blank']]
   assert hashlib.sha256(Path(v['source']).read_bytes()).hexdigest()==v['sha']
   src=index[k,v['advice'],mode=='DX'];secs+=v['elapsed']
  x,=[a for a in report if a['mode']==src and a['key']==k];g.append(x)
 print(mode,[x['mode'] for x in g],sum(x['strict'] for x in g),sum(x['terminal'] for x in g),sum(x['steps'] for x in g),np.sum([x['cost'] for x in g],axis=0),round(secs,2))
print('actual suffixes',np.sum([x['actual'] for x in report if x['mode']!='QA'],axis=0))
for r in report:
 if r['mode']=='DG':
  v,=[v for v in lines(B/'views.jsonl') if v['noun']=='product' and v['view']=='global' and v['k']==r['key']]
  assert v['answer'] not in ('other','insufficient visual evidence') and r['advice']=='mismatch'
assert Counter(x['mode'] for x in report)==dict(QA=4,DZ=4,DD=4,DN=3,DX=2,DG=2)
for mode in ('DD','DN','DT','CN','CT','RN','RT'):
 g=[r for r in reviews if r['mode']==mode]
 print(mode,[r['answer'] for r in g if not r['blank']],sum(r['answer']=='insufficient visual evidence' for r in g if r['blank']))

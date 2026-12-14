from glance18n import *
D=Path('../../v18n')
R=Path('runs')
def read(p):return json.loads(p.read_text())
def row(a):
 m,k=a['mode'],a['key'];p=R/a['run'];events=read(p/'events.json')
 fork=R/(m+'18f')/k/'fork.json'
 base=read(fork) if m.startswith('N') and fork.exists() else {}
 j=base.get('turn',a['actions'][0]['turn'] if m!='ND' else -1)
 step=base.get('step',a['actions'][0]['steps'] if m!='ND' else 10)
 tr=a['track'];last=tr[-5:];z=tr[a['actions'][0]['steps']-10]
 item=next((n for n,v in z['rise'].items() if v>50 and n+'_main' in z['gripped']),None)
 calls=[c for c in events['calls'] if c['i']>j]
 req=[r for r in events['requests'][j+1:] if r['usage']]
 h=read(p/'history.json')
 moves=[]
 for c in calls:
  if c['tool']=='place_on_support':
   response=read(p/(str(c['i'])+'.response.json'))
   f=next(x for x in response['choices'][0]['message']['tool_calls'] if x['id']==c['id'])
   target=json.loads(f['function']['arguments']).get('target_id','')
   moves.append(('table' if target.startswith('surface_') else 'region',c['result'].get('error') or c['result'].get('reason') or c['result'].get('status')))
 return dict(mode=m,key=k,run=p.name,parent=base.get('parent'),held=item,review=base.get('review'),step=step,end=a['steps'],official=a['official'],placed=bool(a['actions'][-1].get('placed')),basket=sorted(set.intersection(*(set(x['basket_contacts']) for x in last))),jaw=last[-1]['gripped'],calls=[c['tool'] for c in calls],moves=moves,termination=events['termination'],final=h[-1]['content'] if h[-1]['role']=='assistant' else None,requests=len(req),tokens=sum(r['usage']['total_tokens'] for r in req),seconds=round(sum(r['s'] for r in req),2))
if __name__=='__main__':
 rows=[row(a) for a in data('../../v18m/finaleval') if (a['mode'],a['key'])!=('MB','J6')]+[row(a) for a in data(D/'evaluation')]
 (D/'summary.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows))
 for x in rows:print(x['mode'],x['key'],x['held'],x['review'],x['moves'],x['termination'],x['placed'],x['requests'],x['tokens'],x['seconds'])

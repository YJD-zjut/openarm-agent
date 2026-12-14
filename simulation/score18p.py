from pairs18p import *
folder=sys.argv[1] if len(sys.argv)>1 else 'probe'
idx=json.loads((D/'index.json').read_text())
cost=0;seconds=0;groups=defaultdict(Counter);paired=defaultdict(dict)
for i,m in enumerate(idx):
 if m['split']!='diagnostic':continue
 a=json.loads((D/f'{folder}/{i}.received.json').read_text())
 r=a['response'];cost+=r['usage']['total_tokens'];seconds+=a['s']
 v=r['choices'][0]['message']['content'].strip()
 y=m['label'];prior=m['prior']
 g='neutral' if prior=='none' else 'true_hint' if prior==y else 'false_hint'
 groups[g][v]+=1;groups[g]['correct']+=int(v==y)
 paired[m['state'],prior][y]=v
print(cost,seconds)
for k,v in groups.items():print(k,str(v)[:220])
for p in ['none','match','mismatch']:
 z=[v for (s,t),v in paired.items() if t==p]
 print(p,len(z),sum(v=={'match':'match','mismatch':'mismatch'} for v in z))

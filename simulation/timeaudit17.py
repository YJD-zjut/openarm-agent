from audit17 import *
q=load('time/pred.json')
dec=rows('decisions')
o=load('outcomes.json')
truth={r['i']:r['truth'] for r in o}
out={}
for z in q['bag']:
    i=z['i']
    out[i]=z['label']==truth[i][dec[i-1700]['a']['far']]
raw=[json.loads(f.read_text()) for f in (D/'time').glob('17*.json')]
r=dict(n=len(raw),written=len(out),correct=sum(out.values()),select=sum(truth[int(i)].get(s)==dec[int(i)-1700]['t'] for i,s in q['pred'].items()),tokens=sum(a['response']['usage']['total_tokens'] for a in raw),wall=sum(a['wall'] for a in raw))
print(r)
(D/'timeaudit.json').write_text(json.dumps(r))

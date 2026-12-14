"""Offline matched-query and identity audit. No actions."""
from pathlib import Path
import json
from collections import Counter
D=Path('runs/pilot17')
def load(n):return json.loads((D/n).read_text())
def rows(n):return list(map(json.loads,(D/(n+'.jsonl')).read_text().splitlines()))
def main():
    o=load('outcomes.json')
    truth={a['i']:a['truth'] for a in o}
    lifts={(a['i'],a['side']):a['lift'] for a in o}
    dec=rows('decisions')
    assert set(truth)==set(range(1700,1716))
    assert all((d['i'],s) in lifts for d in dec[8:] for s in d['a'].values() if s!='U')
    assert all(a['pixel_mae']<=1 for a in rows('physical'))
    bags=load('matched/writes.json')
    pred=load('matched/choices.json')
    out={}
    for v,b in bags.items():
        c=Counter()
        for a in b:
            i=a['i']
            assert i<1708
            c['written']+=1
            c['correct_write']+=int(a['label']==truth[i][dec[i-1700]['a']['far']])
        for d in dec[8:]:
            i=d['i']
            s=pred[str(i)][v]
            c['select']+=int(truth[i].get(s)==d['t'])
            c['observed_branch']+=int((i,s) in lifts)
            c['lift']+=int(d['t'] in lifts.get((i,s),[]))
        out[v]=dict(c)
    for k in dec[-1]['a']:
        out[k]=dict(changed=0,improved=0,harmed=0)
        for d in dec[8:]:
            i=d['i']
            x,y=d['a']['far'],d['a'][k]
            if x==y:continue
            out[k]['changed']+=1
            a,b=[d['t'] in lifts.get((i,s),[]) for s in (x,y)]
            out[k]['improved']+=int(b and not a)
            out[k]['harmed']+=int(a and not b)
    out['physical']=dict(n=len(o),single_lift=sum(len(a['lift'])==1 for a in o),wall=sum(a['wall'] for a in rows('physical')))
    out['matched_usage']=dict(n=0,tokens=0,wall=0)
    for f in (D/'matched').glob('17*.json'):
        r=json.loads(f.read_text())
        c=out['matched_usage']
        c['n']+=1
        c['tokens']+=r['response']['usage']['total_tokens']
        c['wall']+=r['wall']
    (D/'audit.json').write_text(json.dumps(out,indent=2))
    print(out)
if __name__=='__main__':main()

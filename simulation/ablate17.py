"""Exploratory offline no-motion and label substitution. Never passed to actors."""
from pilot17 import D,T,read,pair
from pathlib import Path
import json
from itertools import combinations
def rows(k):return list(map(json.loads,(D/(k+'.jsonl')).read_text().splitlines()))
def main():
    dec=rows('decisions')
    bag=rows('bank')[-1]['bank']
    truth={r['i']:r['truth'] for r in json.loads((D/'outcomes.json').read_text())}
    X={r['i']:pair(Path('runs/cross14')/str(r['i'])) for r in dec}
    def score(b):
        act={}
        for d in dec[8:]:
            i=d['i']
            act[i]=read(b,X[i],d['t'],d['a']['far'])[0]
        return dict(correct=sum(truth[i].get(a)==dec[i-1700]['t'] for i,a in act.items()),sides=''.join(act.values()),labels=len(b))
    before=[]
    for d in dec[:8]:
        i=d['i']
        s=d['a']['close']
        if s in ('L','R'):
            for j,k in enumerate('LR'):
                before.append(dict(i=i,feature=X[i][j].tolist(),label=d['t'] if k==s else T[1-T.index(d['t'])]))
    result={'no_action':score(before),'prefix':{str(k):score(before[:2*k]) for k in range(1,9)}}
    for name in ['post','naive']:
        b=bag[name]
        bad=[j for j,r in enumerate(b) if truth[r['i']][dec[r['i']-1700]['a']['far']]!=r['label']]
        result[name+'_oracle']={}
        for n in range(len(bad)+1):
            result[name+'_oracle'][n]=[score([dict(r,label=T[1-T.index(r['label'])]) if j in ix else r for j,r in enumerate(b)])['correct'] for ix in combinations(bad,n)]
    (D/'ablate.json').write_text(json.dumps(result,indent=2))
    print(result)
if __name__=='__main__':main()

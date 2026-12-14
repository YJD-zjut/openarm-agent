"""Run offline only after the pilot. No rewards or labels returned to actor."""
import json
from pathlib import Path
from collections import Counter,defaultdict
from oracle13 import report,OffScreenRenderEnv
R=Path('runs')
D=R/'pilot17'
def load(k):
    return list(map(json.loads,(D/(k+'.jsonl')).read_text().splitlines()))
def main():
    dec=load('decisions')
    assert [d['i'] for d in dec]==list(range(1700,1716))
    ph=load('physical')
    runs={(p['scene'],p['choice']):p for p in ph}
    assert len(runs)==len(ph)
    bags=load('bank')[-1]['bank']
    answers={}
    stats=defaultdict(Counter)
    outcomes=[]
    for d in dec:
        i=d['i']
        f=R/'cross14'/str(i)
        xyz=json.loads((f/'oracle.json').read_text())['xyz']
        names=['alphabet soup','tomato sauce']
        names.sort(key=lambda n:xyz[n.replace(' ','_')+'_1'][1])
        truth=dict(zip('LR',names))
        answers[i]=truth
        env=OffScreenRenderEnv(bddl_file_name=str(f/'task.bddl'),camera_heights=384,camera_widths=384,camera_depths=True)
        try:
            env.seed(101)
            env.reset()
            for side,label in truth.items():
                if (i,side) not in runs:continue
                p=runs[i,side]
                m=report(env,R/p['run'])
                o=m['objects']
                lift=[]
                for j,n in enumerate(names):
                    x=o[n.replace(' ','_')+'_1']
                    if x['end'][2]-x['start'][2]>.05 and o[names[1-j].replace(' ','_')+'_1']['shift_mm']<=10:
                        lift.append(n)
                p['lift']=lift
                outcomes.append(dict(i=i,side=side,truth=truth,lift=lift,**m))
        finally:
            env.close()
        for k,s in d['a'].items():
            c=stats[('train/' if i<1708 else 'test/')+k]
            c['n']+=1
            c['selection']+=int(truth.get(s)==d['t'])
            if s=='U' or (i,s) not in runs:
                c['no_execution']+=1
                continue
            p=runs[i,s]
            c['correct_lift' if d['t'] in p['lift'] else 'wrong_lift' if p['lift'] else 'no_lift']+=1
            c['execution_ms']+=round(1000*p['wall'])
    for k,bag in bags.items():
        for z in bag:
            i=z['i']
            chosen=dec[i-1700]['a']['far']
            key=stats['writes/'+k]
            key['n']+=1
            key[z['label']]+=1
            key['correct']+=int(answers[i][chosen]==z['label'])
    for r in load('queries'):
        c=stats['requests/'+r['v']]
        c['n']+=1
        c['wall_ms']+=round(r['wall']*1000)
        for k in ['prompt_tokens','completion_tokens']:c[k]+=r['usage'][k]
        c['cached']+=r['usage']['prompt_tokens_details']['cached_tokens']
    (D/'outcomes.json').write_text(json.dumps(outcomes,indent=2))
    (D/'scores.json').write_text(json.dumps(stats,indent=2))
    print(dict(stats))
if __name__=='__main__':main()

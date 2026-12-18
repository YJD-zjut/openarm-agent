"""Independent review of Git evidence only. Never loads a robot or model."""
import json,sys,hashlib,re
from pathlib import Path
from rua_e.tasks import task

def review(p):
    read=lambda f:json.loads((p/f).read_bytes())
    hashes={k:v for v,k in (l.split() for l in (p/'SHA256SUMS').read_text().splitlines())}
    sizes={k:int(v) for v,k in (l.split() for l in (p/'sizes.tsv').read_text().splitlines())}
    assert hashes.keys()==sizes.keys() and len(hashes)==715
    assert all(re.fullmatch('[0-9a-f]{64}',h) for h in hashes.values())
    d=read('results.json')
    out=dict(manifest=hashlib.sha256((p/'SHA256SUMS').read_bytes()).hexdigest(),
             bytes=sum(sizes.values()),scope='summary and manifest only, no remote physics or images')
    calls={}
    for tag,v in d.items():
        if tag.startswith('N'):continue
        if tag.startswith('X'):
            assert v['proposal_only'] and v['bridge_id'] not in calls
            calls[v['bridge_id']]=v
            continue
        key=v['case']
        assert key!='E06'
        goal=v['goal']
        candidates=[task(key,g) for g in (['hold','place'] if goal=='observe' else [goal])]
        cfg,_,idx,_=next(c for c in candidates if c[3]==v['config_sha'])
        for f in ['physics.npz','contacts.json','config.json','operations.json']:
            assert sizes['./runs/'+v['run']+'/'+f]>0
        if goal!='observe':
            for at in ('T1','last'):
                if at not in v:continue
                a=v[at]
                for role,i in [('target',idx),('other',1-idx)]:
                    assert a[role]['block']=='block'+str(i) and a[role]['color']==cfg['objects'][i][3]
                assert a['physical']==a['target']['held' if goal=='hold' else 'placed']
                assert a['disturbed']==(a['other']['excursion_m']>.005)
                if a['physical'] and goal=='place':
                    assert a['target']['stable_support'] and a['target']['retreat'] and a['target']['zone_error_m']<=.015
            out[tag]=[key,goal,v['last']['physical'],v['last']['disturbed']]
        if 'responses' in v:
            assert len(v['responses'])==v['requests'] and sum(q['tokens'] or 0 for q in v['responses'])==v['tokens']
            for q in v['responses']:
                assert q['bridge_id'] not in calls
                calls[q['bridge_id']]=q
    for k in calls:
        for f in ['wire','response']:assert sizes['./bridge/'+k+'.'+f]>0
    out['calls']=len(calls)
    out['unknown_usage']=sum(q['tokens'] is None for q in calls.values())
    out['known_tokens']=sum(q['tokens'] or 0 for q in calls.values())
    out['withdraw_mm']={}
    for tag,x in read('withdraw.json').items():
        assert x['run']==d[tag]['run']
        if tag in ('A04','F07'):assert [x['target'],x['actual']['minimum'][1]] in x['stop_pairs']
        out['withdraw_mm'][tag]=[x[k]['minimum'][0] for k in ['commanded_arm','actual','frozen_object']]+[x.get('post_step_locked',[None])[0]]
    passive=d['N01']['comparison']
    assert set(passive)=={d[t]['run'] for t in ('F03','F06','A02')}
    for tag in ('F03','F06','A02'):
        x=passive[d[tag]['run']]
        assert x['sampled_other_contacts']==0
        assert abs(x['measured_mm']-1000*d[tag]['last']['other']['excursion_m'])<1e-9
        assert abs(x['measured_mm']-x['passive_mm'])<=x['max_difference_mm']+1e-9
    out['passive_max_difference_mm']=max(q['max_difference_mm'] for q in d['N01']['comparison'].values())
    return out

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    print(json.dumps(review(Path(sys.argv[1])),indent=2))

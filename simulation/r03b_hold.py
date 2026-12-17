"""Pair the first hold at identical world goal; terminal substep vs FK are distinct."""
from r03b_metrics import *
import gzip
from r02e_audit import verify

def compare(p,end):
    f=p/'a11.jsonl.gz'
    seq=list(map(json.loads,gzip.open(f))) if f.exists() else list(rows(p/'evaluation/a11.jsonl'))
    t=[r for r in seq if r['index'][1]==1]+[seq[-1]]; t=t[1:]
    assert len(t)>=end+12
    a=list(rows(p/'control/audit.jsonl'))
    hold=next(z for z in a if z['start']==end)
    assert hold['cmd']['hold_steps']==12
    assert hold['cmd']['xyz']==target()['cmd']['xyz']
    assert not hold['receipt']['first']
    def metric(r):
        return dict(time=r['time'],mm=1000*math.dist(r['tcp'],hold['cmd']['xyz']),jaw=r['ctrl'])
    samples=t[end-1:end+12]
    return dict(reference=hold['cmd'],series=[metric(r) for r in samples],
                speed_in_mm_s=math.dist(t[end-1]['tcp'],t[end-2]['tcp'])*20000,
                peak_sub_mm=max(metric(r)['mm'] for r in seq if r['key'][0]==hold['receipt']['execution']))
if __name__=='__main__':
    out={}
    for k in ['D1','D2']:
        p=Path('r03b_data')/k
        np.testing.assert_allclose(trace(p)[:50],trace(Path('r03b_data/segments')),rtol=0,atol=1e-10)
        out[k]=compare(p,50)
        out['E'+k]=compare(Path('runs')/json.load(open('r02_evidence/E/ledger.json'))[k]['id'],47)
    for k,x in out.items():
        print(k,x['speed_in_mm_s'],x['peak_sub_mm'],[round(r['mm'],3) for r in x['series']])
    Path('r03b_data/hold.json').write_text(json.dumps(out,indent=2))

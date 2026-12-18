"""Post-run factor audit. Never imported by live actor."""
from pathlib import Path
import gzip,json,math
from r03d_place_score import score,SIDE
from r03d_factor import crossed,command

def inspect(tag):
    p=Path('r03c_data')/tag
    trace=(p/'evaluation/trace.jsonl').read_bytes().splitlines()
    assert trace[:10]==Path('r03c_data/D29/evaluation/trace.jsonl').read_bytes().splitlines()[:10]
    raw=(p/'control/audit.jsonl').read_bytes()
    assert raw==gzip.decompress((p/'boundary.jsonl.gz').read_bytes())
    a=list(map(json.loads,raw.splitlines()))
    assert len(trace)==a[-1]['end']
    assert a[1]['cmd']==command(tag)
    if tag!='D29':assert a[1]['cmd']['xyz']==crossed(tag[4:])['xyz_m']
    with gzip.open(p/'a11.jsonl.gz') as f:rows=list(map(json.loads,f))
    assert len(rows)==25*len(trace)+len(a)
    terms=[r for r in rows if r['terminal']]
    z=lambda r:r['objects']['19']['xyz'][2]
    dz=lambda r:1000*(z(r)-z(terms[0]))
    complete=a[-1]['receipt']['status']=='segment_finished'
    if complete:
        score(tag)
        assert a[-1]['receipt']['steps']==12
    def ok(r):
        return (not r['objects']['19']['links'] and dz(r)>30 and
                {SIDE[i] for i,j,v in r['fingers'] if j==19 and v}=={0,1})
    return dict(steps=len(trace),goal=a[1]['cmd']['xyz'],actual=terms[1]['tcp'],
                endpoint_mm=math.dist(terms[1]['tcp'],a[1]['cmd']['xyz'])*1000,
                peak_mm=max(map(dz,rows[251:])),last_mm=dz(rows[-1]),
                first=a[-1]['receipt']['first'],last_status=a[-1]['receipt']['status'],
                strict_tail=all(map(ok,rows[-301:])) if complete else None,
                min_tail_mm=min(map(dz,rows[-301:])) if complete else None)
if __name__=='__main__':
    print(json.dumps({k:inspect(k) for k in ('D29','D30-z','D30-xy','D30-both')},indent=2))

"""Read only. Run against git archive of simulation/r03c_data."""
from pathlib import Path
import json,hashlib,gzip,sys
if not __debug__:raise RuntimeError('assertions needed')


def audit(root,n,parent):
    d=root/n
    def lines(path):return list(map(json.loads,path.read_bytes().splitlines()))
    t=(d/'evaluation/trace.jsonl').read_bytes()
    assert t.startswith((root/parent/'evaluation/trace.jsonl').read_bytes())
    checked=0
    for file,h in json.loads((d/'files.json').read_text()).items():
        p=d/file
        if p.exists():b=p.read_bytes()
        elif (d/(p.name+'.gz')).exists():b=gzip.decompress((d/(p.name+'.gz')).read_bytes())
        else:continue
        assert hashlib.sha256(b).hexdigest()==h
        checked+=1
    log=lines(next(d.glob('?'*32+'.jsonl')))
    commands=[x for x in log if x['kind']=='dispatch']
    rc={x['call_id']:x['result'] for x in log if x['kind']=='receipt'}
    ctrl=lines(d/'control/audit.jsonl')
    assert len(commands)+1==len(ctrl)
    for cmd,y in zip(commands,ctrl[1:]):
        assert cmd['execution']==y['receipt']['execution'] and cmd['cmd']==y['cmd']
    assert rc['stale']['status']=='not_started' and rc['stale']['reason']=='hold_reference_unavailable'
    assert [x['execution'] for x in commands[-2:]]==[rc[k]['execution'] for k in ('down','here')]
    assert commands[-1]['cmd']['xyz']==rc['down']['body']['eef']
    raw=list(map(json.loads,gzip.open(d/'a11.jsonl.gz')))
    assert sum(not x['terminal'] for x in raw)==25*len(t.splitlines())
    for k in ['here','down']:
        r=rc[k];f=r['physical_feedback']
        assert f['force_N'] is None and f['load_transfer']=='unknown' and f['settled']=='unknown'
        if r['status']=='unknown':
            assert 'end_step' not in f and log[-1]['locked'] and log[-1]['unknown']
        else:
            assert f['end_step']==r['body']['steps']
    hold=[x for x in raw if x['key'][0]==rc['here']['execution']]
    missed=[r for r in hold if not r['terminal'] and not r['objects']['19']['links']]
    bad=next((r for r in hold if r['error']),None)
    if bad:assert ctrl[-1]['receipt']['first']['sample']==bad['index']
    print(n,checked,len(t.splitlines()),rc['down']['physical_feedback']['stop'],
          rc['here']['status'],len(missed),missed[0]['index'] if missed else None,
          max((r['objects']['19']['clearance'] for r in missed),default=None),
          (bad['index'],bad['error']) if bad else None)


if __name__=='__main__':
    for tag,parent in [('FS01','ES10'),('FS02','ES09')]:audit(Path(sys.argv[1]),tag,parent)

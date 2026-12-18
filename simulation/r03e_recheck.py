"""Offline only. Reconstruct hold, motion and non-target displacements from archives."""
import gzip,json,sys,math,tempfile
from pathlib import Path
from r03e_wire import audit
from r01_a11_score import assess,extension,evidence,read
from r01_d046 import digest
from r03d_place_score import score

def check(tag):
    target={'ES06':'21','ES07':'19','ES09':'19','ES10':'19'}[tag]
    d=Path('r03c_data')/tag
    wire=audit(tag)
    cfg=json.loads((d/'config.json').read_bytes())
    assert cfg['r03e_boxes']==('E02' if tag in ('ES06','ES10') else 'E05')
    cmds=read(d/'control/audit.jsonl')
    report=dict(target=target,steps=wire['steps'],cost=wire['totals'],span=wire['span_s'])
    trace=read(d/'evaluation/trace.jsonl')
    assert len(trace)==wire['steps'] and all(len(t['state'])==110 for t in trace)
    off={'19':10,'21':24}[target]
    # 4102 XML free joints. Include passive drift, no claim of hand causation.
    report['other_slot_peak_mm']={str(j):1000*max(math.dist(t['state'][j:j+3],
        trace[9]['state'][j:j+3]) for t in trace[9:]) for j in range(10,59,7) if j!=off}
    if any(a['errors'] or a['error'] or a['receipt']['status']!='segment_finished' for a in cmds):
        return dict(report,interrupted=cmds[-1]['receipt'],completion=None)
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'evaluation'
        f.mkdir()
        (f.parent/'control').symlink_to((d/'control').resolve())
        (f/'trace.jsonl').symlink_to((d/'evaluation/trace.jsonl').resolve())
        for k in ('boundary','a11'):
            (f/(k+'.jsonl')).write_bytes(gzip.decompress((d/(k+'.jsonl.gz')).read_bytes()))
        assert (f/'boundary.jsonl').read_bytes()==(d/'control/audit.jsonl').read_bytes()
        rows=evidence(f,wire['steps'],[digest(a) for a in cmds])
    rows=rows[next(i for i,x in enumerate(rows) if x['terminal'] and x['key'][0]=='init'):]
    assert math.dist(trace[9]['state'][off:off+3],rows[0]['objects'][target]['xyz'])<1e-4
    def speed(a,b):
        return math.dist(a['tcp'],b['tcp'])/(b['time']-a['time'])
    report.update(peak_sample_tcp_m_s=max(speed(a,b) for a,b in zip(rows,rows[1:]) if b['time']>a['time']+.001),
        peak_displacement_mm={k:max(math.dist(r['objects'][k]['xyz'],o['xyz']) for r in rows)*1000
                              for k,o in rows[0]['objects'].items()},
        contact_pairs=sorted({(i,j) for r in rows for i,j,*_ in r['pairs']}))
    if tag in ('ES06','ES07'):
        t0=assess(rows[:-126],target)
        assert t0==json.loads((d/'evaluation/t0.json').read_bytes())
        verdict=extension(rows[-127],rows[-126:],target)
        assert all(min(x['objects'][target]['clearance'],x['objects'][target]['xyz'][2]-
                       rows[0]['objects'][target]['xyz'][2])>t0['tolerance'] for x in rows[-126:])
        assert verdict==json.loads((d/'evaluation/extension.json').read_bytes())['verdict']
        report.update(t0=t0,extension=verdict)
    else:
        report.update(placement=score(tag))
    return report

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    print(json.dumps({tag:check(tag) for tag in sys.argv[1:]},indent=2))

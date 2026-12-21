"""Retain unsuccessful runs too. RUNLOG is combined stdout/stderr; never rerun."""
from pathlib import Path
import json,sys,hashlib
from r02e_audit import archive,inspect,verify
root=Path('r03c_data')

def store(f):
    tag=f.name
    if not ((tag.startswith('R04S') and tag[4:].isdigit()) or tag.startswith('FS') or (tag.startswith('G2S') and tag[3:].isdigit()) or (tag.startswith('GS') and tag[2:].isdigit())):raise ValueError(tag)
    raw=Path(next(x for x in f.read_text().splitlines() if x.startswith('/home/')))
    out=root/tag
    archive(raw,out)
    load=raw/'evaluation/loads.jsonl.gz'
    if load.exists():
        (out/'evaluation'/load.name).write_bytes(load.read_bytes())
    (out/'exit.txt').write_bytes(f.read_bytes())
    errors=[]
    data=inspect(raw,errors=errors)
    data['errors']=errors
    out.with_suffix('.json').write_text(json.dumps(data,indent=2))
    print(tag,raw.name,data['steps'],data['requests'],data['tokens'],data['file_span_s'])

def events(tag):
    d=root/tag
    verify(d)
    return list(map(json.loads,next(d.glob('?'*32+'.jsonl')).read_bytes().splitlines()))

def control(tag,parent):
    e=events(tag)
    r={v['call_id']:v['result'] for v in e if v['kind']=='receipt'}
    assert r['stale']['status']=='not_started' and r['stale']['reason']=='hold_reference_unavailable'
    assert not any(v['kind']=='dispatch' and v['cmd'].get('hold_steps') and v['cmd']['xyz']!=r['down']['body']['eef'] for v in e)
    down=r['down']['physical_feedback']
    hold=r['here']['physical_feedback']
    assert hold['accepted']['xyz']==r['down']['body']['eef'] and hold['start_step']==down['end_step']
    def trace(t):return (root/t/'evaluation/trace.jsonl').read_bytes()
    assert trace(tag).startswith(trace(parent))
    audit=list(map(json.loads,(root/tag/'control/audit.jsonl').read_bytes().splitlines()))
    if hold['stop']=='unknown':
        assert e[-1]['unknown'] and e[-1]['locked'] and audit[-1]['receipt']['status']=='unknown'
    else:
        assert hold['stop']=='motion_completed' and not e[-1]['unknown']
    print(tag,down['stop'],down['target_minus_actual_world_m'][2],hold['stop'],audit[-1]['receipt']['first'])

if __name__=='__main__':
    for f in sys.argv[1:]:store(Path(f))
    control('FS01','ES10')
    control('FS02','ES09')

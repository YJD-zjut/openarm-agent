"""Read only. Boundary facts do not replace an independent hold extension."""
import json,sys,gzip,tempfile
from pathlib import Path
from r03e_wire import audit
from r03f_evidence import events,root
from r01_a11_score import assess,extension,evidence,read
from r01_d046 import digest
from r03d_place_score import score
from rua_f.evidence import assessment

def measure(tag):
    from r03f_free import CASES
    scene,stable={'FS55':('E02',False),**{k:(v[0],False) for k,v in CASES.items()},'FS06':('E02',False),'FS07':('E02',True),
                  'FS08':('E05',True),'FS09':('E05',False)}[tag]
    e=events(tag)
    d=root/tag
    assert json.loads((d/'config.json').read_bytes())['r03e_boxes']==scene
    wire=audit(tag)
    layouts=[x['stable'] for x in e if x['kind']=='context_layout']
    sent=len(wire['turns'])
    if tag.startswith('G2S'):
        # Each capacity decision may render a second (projected) alternative.
        # Only accepted wires are responses; the second render is not a turn.
        choices=[x for x in e if x['kind']=='capacity_choice']
        pre=[x for x in e if x['kind']=='preflight']
        assert len(choices)==len(pre)==sent and len(layouts)==sent+sum(x['full']+4096>x['window'] for x in choices)
        assert all(not v for v in layouts)
        for a,b in zip(choices,pre):
            assert a['selected']==b['expected'] and a['selected']<=a['full']
        layouts=[False]*sent
    reservation=None
    if len(layouts)==sent+1:
        # One stored but unsent preflight is not an accepted generation.
        last=e[-2]
        assert last['kind']=='preflight' and last['turn']==sent+1 and e[-1]['kind']=='end'
        stem=str(sent+1)
        files=json.loads((d/'files.json').read_bytes())
        assert files[stem+'.wire']==last['wire'] and not (d/(stem+'.response')).exists()
        assert not any(x['kind']=='delivery' and x['wire']==last['wire'] for x in e)
        assert (d/'exit.txt').read_text().strip().endswith('RuntimeError: token reservation')
        output=json.loads((d/(stem+'.wire.refs')).read_bytes())['max_tokens']
        n=last['expected']
        assert n>0 and last['spent']==wire['totals']['tokens']
        assert n+output>32768 or (tag!='FS55' and last['spent']+n+output>320000)
        reservation=dict(turn=sent+1,prompt=n,max_output=output,spent=last['spent'])
    assert layouts==[stable]*(sent+int(reservation is not None))
    calls=[c for t in wire['turns'] for c in t['calls']]
    last=[x['result'] for x in e if x['kind']=='effect']
    result=dict(scene=scene,layout='tail' if stable else 'head',steps=wire['steps'],
        requests=sent,cost=wire['totals'],span_s=wire['span_s'],
        exact_repeats=wire['identical_call_count'],tools=[c['name'] for c in calls],
        unoffered=[c['name'] for c in calls if not c['offered']],
        effects=[(r['status'],r.get('reason'),r.get('steps')) for r in last])
    if reservation:result['unsent_preflight']=reservation
    stop={k:e[-1].get(k) for k in ('kind','unknown','locked')}
    stop['answer']=any(x['kind']=='answer' for x in e)
    cmds=read(d/'control/audit.jsonl')
    actual={}
    strict=None
    if cmds and any(a['error'] or a['errors'] for a in cmds):
        # Terminal geometry is diagnostic even if a control criterion blocked extension.
        raw=list(map(json.loads,gzip.open(d/'a11.jsonl.gz')))
        begin=next(i for i,r in enumerate(raw) if r['terminal'] and r['key'][0]=='init')
        if raw[-1]['terminal'] and not raw[-1]['error']:
            actual['diagnostic_terminal_only']=assess(raw[begin:],'19')
        actual['control_errors']=[(c['error'],c['errors']) for c in cmds if c['error'] or c['errors']]
    if not any(a['errors'] or a['error'] or a['receipt']['status']!='segment_finished' for a in cmds):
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
        if scene=='E02' and tag not in CASES and tag!='FS55':
            f=d/'evaluation'
            extended=(f/'extension.json').exists()
            base=rows[:-126] if extended else rows
            t=assess(base,'19')
            actual.update(at_stop=t,extended=extended)
            if (f/'t0.json').exists():
                assert t==json.loads((f/'t0.json').read_bytes())
                if t['reason']!='eligible':strict=False
            if extended:
                v=extension(base[-1],rows[-126:],'19')
                if v=='short_hold' and any(min(r['objects']['19']['clearance'],
                    r['objects']['19']['xyz'][2]-rows[0]['objects']['19']['xyz'][2])<=t['tolerance']
                    for r in rows[-126:]):v='unknown_clearance'
                assert v==json.loads((f/'extension.json').read_bytes())['verdict']
                actual['extension']=v
                strict=v=='short_hold'
        else:
            actual=score(tag)
            if not actual.get('short_observation'):strict=actual['verified']
    if stop['unknown'] or stop['locked']:strict=None
    result.update(assessment(trial=tag,actual=actual,strict=strict,actor='free',stop=stop))
    return result

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    for name in sys.argv[1:]:print(json.dumps(measure(name),allow_nan=False))

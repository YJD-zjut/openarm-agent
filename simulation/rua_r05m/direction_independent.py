"""Independent scoped direction property and actual D109/110 record audit."""
import json,hashlib,math,os,xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np

def main(root,parent):
    root=Path(root);parent=Path(parent);scope={};exec(compile((root/'direction.py').read_text(),'actual-fixed-direction','exec'),scope);f=scope['directed_translation']
    for d in np.r_[np.zeros((1,3)),np.random.default_rng(832).uniform(-.4,.4,(1000,3))]:
        old=np.clip(38*d,-.53,.53);new=f(d,old)
        assert np.all(np.abs(new)<=np.abs(old)) and np.linalg.norm(np.cross(d,new))<1e-14
    # Deliberately outside original Servo's uniform gain/cap domain: not a production counterexample.
    outside=f([1,1,0],[1,.2,0]);assert np.linalg.norm(np.cross([1,1,0],outside))>.1
    original_prefix=(parent/'evaluation/trace.jsonl').read_bytes().splitlines(keepends=True)[:10];runs=[]
    for p in sorted((root/'raw').iterdir()):
        if not (p/'control/audit.jsonl').is_file():continue
        def lines(n):return [json.loads(x) for x in (p/n).read_text().splitlines()]
        trace=(p/'evaluation/trace.jsonl').read_bytes().splitlines(keepends=True);assert trace[:10]==original_prefix
        profile=json.loads((p/'re_window.json').read_text());assert profile['directed_empty'] is True and profile['segment_max']==54
        ledger=lines(next(p.glob('[0-9a-f]'*32+'.jsonl')).name);receipt=next(x['result'] for x in reversed(ledger) if x['kind']=='receipt' and 'resolved' in x.get('result',{}));target=np.array(receipt['resolved']['xyz'])
        clock=lines('clock.jsonl');samples={x['step']:np.array(x['eef']) for x in clock if x['kind']=='sample'};inputs=[x for x in clock if x['kind']=='input' and x['step']>10]
        with np.load(p/'0.npz',allow_pickle=False) as initial:
            assert int(initial['steps'])==10
            samples[10]=initial['eef'].copy()
        actual_commands=[]
        for x in inputs:
            delta=target-samples[x['step']-1];old=np.clip(38*delta,-.53,.53);expected=f(delta,old);u=np.array(x['u'][:3])
            assert np.allclose(u,expected,rtol=0,atol=1e-12)
            assert np.all(np.abs(u)<=np.abs(old)+1e-12)
            actual_commands.append(u)
        servo=json.loads((p/'servo.json').read_text());assert len(servo)==len(inputs)-(receipt['status']=='interrupted')
        assert all(np.allclose(x['command'],y,rtol=0,atol=1e-12) for x,y in zip(servo,actual_commands))
        a11=lines('evaluation/a11.jsonl');contacts=sum(bool(x['fingers']) for x in a11)
        if receipt['status']=='motion_completed':assert contacts==0 and math.dist(receipt['body']['eef'],target)<.001
        else:assert receipt['reason']=='contact_latch' and contacts>0
        controls=lines('control/audit.jsonl');assert controls[-1]['receipt']['stop_confirmed'] is None
        assert not list(p.glob('*.response'))
        runs.append(dict(run=p.name,steps=len(trace),action_steps=len(inputs),servo_rows=len(servo),status=receipt['status'],error_m=math.dist(receipt['body']['eef'],target),robot_contact_samples=contacts,first_guard=controls[-1]['receipt']['first']))
    assert len(runs)==2 and sum(x['steps'] for x in runs)==87
    out=dict(contributor='Monitor',source='d3a43e5415b5107d5d5f9eb4711dc38d3a29f91e',archive_sha256=hashlib.sha256((root/'evidence.tar.xz').read_bytes()).hexdigest(),baseline_domain_samples=1001,outside_domain_counterexample=dict(delta=[1,1,0],command=[1,.2,0],result=outside.tolist(),meaning='General per-axis commands need not preserve direction. Original worker is limited to uniform old Servo/no coefficient model; not an observed failure in authorized domain.'),runs=runs,model_calls=0,physical_integrations=0,scope='Actual pre-integration input equals fixed transformation of target minus preceding measured TCP; bounds/servo and original guards reconciled. No independent physics, loaded/close behavior, generic stability or adoption claim.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])

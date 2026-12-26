"""Independent clock/receipt/trajectory check, never import the controller."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import numpy as np

out=Path(os.environ['R04_OUTPUT'])
def rows(p):
    with p.open('rb') as f:
        for x in f:
            yield json.loads(x)
def digest(data):
    return sha256(json.dumps(data,sort_keys=True,allow_nan=False).encode()).hexdigest()

def review(tag,pack):
    folder=out.parent/pack/tag
    attempt=json.loads((folder/('g-attempt-'+tag)).read_bytes())
    assert attempt['model_requests']==0 and attempt['tag']==tag
    driver=subprocess.check_output(['git','show',attempt['code']+':simulation/rua_r06/monitor_witness.py'])
    assert sha256(driver).hexdigest()==attempt['driver_sha256']
    source=out.parent/'I01-R06PACK7/R06S007'/attempt['source']/'control/audit.jsonl'
    assert sha256(source.read_bytes()).hexdigest()==attempt['source_hash']
    root,=folder.glob('?'*32)
    ledger,=root.glob('?'*32+'.jsonl')
    events=list(rows(ledger))
    select=lambda key:[e for e in events if e['kind']==key]
    assert not select('preflight') and events[-1]['kind']=='end' and not events[-1]['unknown']
    motion=list(rows(root/'control/audit.jsonl'))
    assert motion[0]['receipt']['execution']=='init'
    for row,old in zip(motion[1:9],list(rows(source))[1:9],strict=True):
        assert row['cmd']==old['cmd'] and row['end']==old['end']
    prior=motion[0]
    seen=set()
    for row,dispatch,ack in zip(motion[1:],select('dispatch'),select('boundary'),strict=True):
        proof=ack['proof']
        uid=row['receipt']['execution']
        assert uid==ack['execution']==dispatch['execution']==proof['execution'] and uid not in seen
        seen.add(uid)
        assert proof['audit_hash']==digest(row) and proof['command_hash']==digest(dispatch['cmd'])
        assert dispatch['cmd']==row['cmd'] and row['start']==prior['end']
        assert row['end']-row['start']==proof['steps']==row['receipt']['steps']
        assert proof['status']==row['receipt']['status']=='segment_finished'
        assert not row['errors'] and not row['error'] and not row['receipt']['first']
        prior=row
    scheduled,=select('monitor_scheduled')
    attached,=select('monitor_attached')
    request=scheduled['result']['scheduled']
    assert request==attached['request']
    obs,=[x for x in select('observation') if x['snapshot']==request['snapshot']]
    watched,=[x for x in motion[1:] if 'watch_pixel' in x['cmd']]
    w=watched['watch_result']
    result,=select('monitor_witness_outcome')
    feedback=result['result']
    assert (obs['steps'],obs['operation'])==(107,8)
    assert w['start']==watched['start']==107 and w['end']==watched['end']
    assert w==feedback['monitor'] and request['spec']==watched['cmd']['watch_pixel']
    assert w['execution']==watched['receipt']['execution']==feedback['execution']
    clock=list(rows(root/'clock.jsonl'))
    samples={x['step']:x for x in clock if x['kind']=='sample'}
    checks=[x for x in clock if x['kind']=='watch_sample']
    target=watched['cmd']['xyz']
    at=lambda i:np.array(samples[i]['eef'])
    start,end=w['start'],w['end']
    assert [x['step'] for x in checks]==list(range(start+1,(w['brake'] or w).get('step',end)+1))
    for x in checks:
        assert x['execution']==w['execution'] and x['changed']==(x['rgb']!=request['spec']['rgb'])
        assert samples[x['step']]['ns'] <= x['ns']
    assert all(not x['changed'] for x in checks[:-1])
    actual=at(end)-at(start)
    residual=np.subtract(target,at(end))
    np.testing.assert_allclose(residual,feedback['target_minus_actual_world_m'],rtol=0,atol=1e-9)
    summary=dict(run=root.name,driver=attempt['code'],operations=len(seen),pixel=request['spec'],
                 watch=w,checks=len(checks),status=feedback['status'],reason=feedback['reason'],
                 command_mm=(1000*(target-at(start))).tolist(),tcp_delta_mm=(actual*1000).tolist(),
                 final_residual_mm=(residual*1000).tolist(),next=None)
    if w['brake']:
        b=w['brake']
        assert b['step']==checks[-1]['step'] and checks[-1]['changed'] and b['rgb']==checks[-1]['rgb']
        assert b['image_sha256']==checks[-1]['image_sha256'] and end>=b['step']+2
        np.testing.assert_allclose(b['anchor'],at(b['step']),rtol=0,atol=1e-9)
        assert (feedback['status'],feedback['reason'])==('partial','visual_revocation')
        summary['anchor_residual_mm']=float(np.linalg.norm(at(end)-at(b['step']))*1000)
        summary['last_step_delta_mm']=float(np.linalg.norm(at(end)-at(end-1))*1000)
    else:
        assert not checks[-1]['changed'] and feedback['status']=='motion_completed'
    follow=motion[motion.index(watched)+1:]
    if follow:
        after,=follow
        succ,=select('monitor_witness_successor')
        assert 'watch_pixel' not in after['cmd'] and 'watch_result' not in after
        assert succ['result']['execution']==after['receipt']['execution']
        summary['next']=dict(start=after['start'],end=after['end'],status=succ['result']['status'],
                             delta_mm=(1000*(at(after['end'])-at(end))).tolist())
    print(tag,feedback['status'],actual*1000,summary['next'])
    return summary

if __name__=='__main__':
    data=[review('R06D001','I01-R06PACK8'),review('R06D002','I01-R06PACKD2')]
    (out/'verified.json').write_text(json.dumps(data,indent=2))

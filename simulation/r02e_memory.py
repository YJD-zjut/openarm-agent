"""E04 isolated presentation only. No production memory writes or review flags."""
import json,sys,time,hashlib
from pathlib import Path
from r02e import Spatial,Body,pins,TASK,trial,evaluate,relation

def extract(p):
    raw=(p/'8.wire').read_bytes()
    msgs=json.loads(raw)['messages']
    call=msgs[-2]['tool_calls'][0]
    assert call['function']['name']=='gripper' and json.loads(call['function']['arguments'])=={'command':'close'}
    assert msgs[-1]['tool_call_id']==call['id']
    b=json.loads(msgs[-1]['content'])['body']
    t=json.loads((p/'evaluation/t0.json').read_bytes())
    assert json.loads((p/'evaluation/extension.json').read_bytes())['verdict']=='short_hold'
    return dict(run=p.name,wire8=hashlib.sha256(raw).hexdigest(),
                raw=dict(command='close',gap_m=b['gap_m'],contact_checks=b['contact_checks']),
                local_time=b['time'],t0=t,extension='short_hold',qualification='exploratory only')

class Geometry(Spatial):
    def feedback(self,cid,r):
        if 'world_m' in r and r.get('status')=='read':
            h=json.loads(str(self.arm.data['hand']))
            if h['time']!=r['measured_sim_s']: raise RuntimeError('clock mismatch')
            r=dict(r,hand=h,relation=relation(h,r['world_m']))
        return super().feedback(cid,r)

def context(group):
    if group=='E2':return ''
    if group not in ('E1','E3'):raise ValueError(group)
    record=json.loads(Path('r02e_source.json').read_text())
    note='\nOptional past simulation record (self-audited only; may be irrelevant): '+json.dumps(record['raw'])+'. Later short hold observed.'
    if group=='E3':
        note+=' Same gripper. Gap and opposed contacts described that local closure only. Object pose and hand alignment can differ; gap alone establishes neither identity nor lasting support. You can disregard this record.'
    return note

if __name__=='__main__':
    group=sys.argv[1]
    task=TASK['K1']+context(group)
    pins()
    b=Body(dict(fixture14=int(sys.argv[2]),initial=0,r02_hand=True))
    try:
        s=(Geometry if group=='E2' else Spatial)(b,'S5')
        try:
            s.event('exploration',arm=group,source='B9' if group!='E2' else None,training=False)
            trial(s,task,time.monotonic()+900)
            evaluate(s,'K1',time.monotonic()+120)
        finally:s.close()
    finally:b.close()

from pathlib import Path
import json, numpy as np
from r01_peer import Review
from r01_api import resolve
root=Path('../../R01')
def test():
    def case():
        return Review('op','v',{'pad':'finger','hand':'palm'},
                      [('finger','bound',a) for a in ('close','carry','release')],
                      [('palm','down')],loaded=True)
    for action,cs,rev,expected in [
        ('close',[('pad','bound')],'v',None),('carry',[('pad','bound')],'v',None),
        ('release',[('pad','bound')],'v',None),('reset',[],'v',None),
        ('down',[('hand','bound')],'v','forbidden'),
        ('carry',[('pad','other')],'v','not_authorized'),
        ('close',[('pad',None)],'v','unbound'),
        ('down',[('other','bound')],'v','part_unknown'),
        ('settle',[],'old','mapping_unknown'),('carry',None,'v','missing_scan')]:
        a=case()
        r=a.seal('op',1,True,((1,26),rev,action,cs))
        assert r.status==('interrupted' if expected else 'segment_finished')
        assert (r.first.reason if r.first else None)==expected
        assert a.seal('op',2,True,None) is r
    a=case();a.record((1,1),'v','down',[('hand','bound')])
    r=a.seal('op',1,False,((1,26),'v','settle',None))
    assert r.status=='unknown' and r.first.sample==(1,1) and r.stop_confirmed is None and r.loaded
    assert case().seal('op',0,True,((0,1),'v','reset',[])).status=='not_started'
    assert case().seal('op',1,True,None).status=='unknown'
    print('synthetic tail, first event, duplicates, missing ACK and load: PASS')
    # Isolated evaluator binding substitution for compatibility testing only.
    parts={n:'finger' for n in ('gripper0_leftfinger','gripper0_rightfinger','gripper0_finger_joint1_tip','gripper0_finger_joint2_tip')}
    parts['gripper0_right_gripper']='palm'
    for p in sorted((root/'guard/raw').glob('*-shadow.json')):
        src=json.loads((root/'lift08/release'/(p.name[:6]+'.json')).read_text())
        d=json.loads(p.read_text())
        for binding in (src['target']+'_1_main','unrelated',None):
            a=Review('op','v',parts,[('finger','bound',k) for k in ('close','carry','hold')],[('palm','down')])
            grouped={}
            for i,j,_,_,names,_ in d['events']:
                idx=next(k for k,n in enumerate(names) if n in parts)
                node,obj=names[idx],names[1-idx]
                grouped.setdefault((i,j),[]).append((node,None if binding is None else 'bound' if binding==obj else 'other'))
            def sample(i,j,cs):
                stage=next(k for k,r in zip(('approach','down','close','carry','hold'),src['results']) if min(i,d['steps'])<=r['steps'])
                return ((i,j),'v',stage,cs)
            tail=grouped.pop((d['steps']+1,-1),None)
            for (i,j),cs in sorted(grouped.items()):a.record(*sample(i,j,cs))
            r=a.seal('op',d['steps'],True,sample(d['steps']+1,-1,tail))
            assert (r.first is None)==(binding==src['target']+'_1_main' and p.name[:6]!='3501-0')
            print(p.stem,binding,r.status,r.first)
    p=Path('runs')/(root/'wire07/tcp.id').read_text().strip()
    call=json.loads((p/'1.response').read_text())['choices'][0]['message']['tool_calls'][0]
    req=json.loads(call['function']['arguments'])
    before=next(e['before'] for e in map(json.loads,next(f for f in p.glob('*.jsonl') if f.name!='context.jsonl').read_text().splitlines()) if e['kind']=='authorized')
    resolve(req,before)
    o=json.loads((root/'lift08/release/3302-0.json').read_text())['preview']['options'][0]
    args={'frame':'world','xyz_m':o['contact_m'],'yaw_world_rad':np.float64(o['yaw_rad'])}
    raw=json.dumps(args,allow_nan=False)
    assert resolve(json.loads(raw),before)==resolve(dict(args,yaw_world_rad=float(o['yaw_rad'])),before)
    print('07 actual JSON yaw',type(req['yaw_world_rad']).__name__,'3302 synthetic JSON roundtrip PASS')
if __name__=='__main__':test()

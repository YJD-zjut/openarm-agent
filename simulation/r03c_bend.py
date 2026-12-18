"""C21 deterministic route witness only. No grasp or automatic retry."""
from r03c import run,json,Path
import math
def probe(s):
    s.source='deterministic'
    rs=json.loads(Path('r03c_data/routes.json').read_bytes())['C18']
    target=rs[0]['target']
    x=s.current()['eef']
    v=min((r['via'] for r in rs[1:] if r['end'] and not any(r['peak'].values())),
          key=lambda p:math.dist(x,p)+math.dist(p,target['xyz']))
    assert target['quat']==[1.,0.,0.,6.123233995736766e-17]
    for i,p in enumerate([v,target['xyz']]):
        a=dict(frame='world',xyz_m=p,yaw_world_rad=0,motion_criteria=target['motion_criteria'])
        if i:
            if s.actor('refresh','observe',{})['status']!='read':return
        pred=s.actor('preview'+str(i),'preview_move',a)
        if pred['status']!='read' or not pred['prediction']['end'] or any(pred['prediction']['peak'].values()):
            print('not dispatched',i);return
        r=s.actor(str(i),'execute_plan',dict(ref=pred['ref']))
        print(p,r['status'],s.current()['steps'])
        if r['status']!='motion_completed' or s.unknown or s.current()['locked']:return
if __name__=='__main__':run(3502,probe)

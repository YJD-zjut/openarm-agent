"""Optional carried partial receipt, checked against all existing contact samples."""
import numpy as np
from r02_motion_criteria import criteria

def partial(a):
    from r01_d046 import residual,ERROR
    from r01_a11_guard import SIDE
    r=a['receipt']
    cmd=a['cmd']
    if not (cmd.get('continuation')=='contact_checked' and
            set(cmd)<={'xyz','quat','motion_criteria','continuation'} and
            {'xyz','quat'}<=set(cmd) and a.get('source46')=='post54' and
            a['error']==ERROR and a['action']=='carry' and a['center'] is None and
            r['status']=='segment_finished' and not r['first'] and not r['loaded'] and
            not (a['errors'] or a['late']) and a['width']==25 and
            r['steps']==a['end']-a['start']==54 and a['scans']==1350 and len(a['samples'])==1351):
        return False
    body=None
    for i,(k,j,t,hits) in enumerate(a['samples']):
        if ((k,j)!=((i//25+1,i%25+1) if i<1350 else (54,26)) or
                not np.isfinite(t) or abs(t-.002*(25*a['start']+i))>=1e-8 or not hits):return False
        bodies={b for g,b,ok in hits}
        if len(bodies)!=1 or any(g not in SIDE or not ok for g,b,ok in hits):return False
        here=next(iter(bodies))
        if body is None:body=here
        if body!=here or {SIDE[g] for g,b,ok in hits}!={0,1}:return False
    if any(kind!='local' for index,hits in a['events'] for g,kind in hits):return False
    e=a['end46'];f=e['contact_facts']
    if not (e['empty'] is False and f==dict(empty=False,supported=False,opposed_recent=True) and
            e['time']==a['sim_time'] and np.isfinite([*e['eef'],*e['quat'],*e['jaw']]).all()):return False
    d=residual(cmd,e);c=criteria(cmd.get('motion_criteria'))
    return bool(np.linalg.norm(d['target_minus_actual_world_m'])>=c['position_m'] or d['rotation_error_rad']>=c['rotation_rad'])

def transferable(a):
    x=a.get('state46')
    if not x or not partial(a):return False
    for key,n in [('ctrl',9),('goal_pos',3),('goal_ori',9),('jaw_target',2),('lag',3)]:
        if np.size(x.get(key))!=n or not np.isfinite(x[key]).all():return False
    f=dict(empty=False,supported=False,opposed_recent=True)
    c=x.get('carriage',{})
    body=a['samples'][0][3][0][1]
    return bool(x['time']==a['sim_time'] and x['g']==1 and x['op']==a['op46'] and not x['empty'] and
                x['track']==f and c.get('body')==body and c.get('air') is True and
                len(c.get('anchor',[]))==3 and len(c.get('prev',[]))==3 and
                np.isfinite(c['anchor']+c['prev']).all() and
                np.linalg.norm(np.subtract(c['prev'],c['anchor']))<=.008 and
                x['actuator_target']==x['ctrl'][-2:] and len(x['qvel'])>=9 and len(x['qpos'])>=9 and
                np.isfinite(x['qvel']+x['qpos']).all())

def scan(x,a):
    body=a['samples'][0][3][0][1]
    o=x['objects'][body] if body in x['objects'] else x['objects'][str(body)]
    return bool(not x['error'] and x['action']=='carry' and
                x['facts']==dict(empty=False,supported=False,opposed_recent=True) and not o['links'])

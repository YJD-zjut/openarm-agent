"""Historical readback only. Retain stopped commands and measured effects.

Compare StreamRUA brain._record_executed_action and PyRUA-Lean's preserved
prefix. We need both a sealed stop and a later successful timed handoff.
No adjustment to the execution guard, operation/snapshot epochs or images.
"""
import json
from .cell_view import compact,display,eligible,exact


def summary(run,parent,value,later):
    if (value.get('status')!='interrupted' or value.get('execution_unknown') is not False
            or value.get('halted') is not False or len(value['components'])!=1
            or not eligible(later)):
        return
    c=value['components'][0]
    r=c['result']
    end=value['output'].get('stop',{})
    g=r.get('execution_guard_state') or {}
    n=r.get('operation_number')
    if (end.get('id')!=c['id'] or end.get('status')!='stopped' or r.get('status')!='stopped'
            or r.get('execution_unknown') or r.get('halted') is not False
            or r.get('refresh_required') is not True or not r.get('attempt_id')
            or g.get('locked') is not False or g.get('run_id')!=run
            or type(n) is not int or not exact(g['operation_number'],n)
            or r['body_measurement']['sim_time']!=g['sim_s']
            or not exact(r['body_measurement']['operation_number'],n)):
        return
    motion=r.get('motion_readback')
    if r.get('partial') is True:
        # A visual brake can have substantial real motion. Preserve the
        # entire measured path summary and event even after a later success.
        if (c['tool']!='execute_grasp_attempt' or r['reason']!='visual_target_changed'
                or r['stages']!=['approach'] or not motion
                or not motion['start_s']<motion['end_s']==g['sim_s']
                or r['surface_tracking']['last']['status']!='invalidated'):
            return
    elif r.get('partial') is False:
        if (c['tool']!='execute_robot_action' or r['reason']!='ik_unreachable'
                or r['stages']!=[] or motion or r['actual_base']['translation_m']!=[0.,0.,0.]
                or r['actual_base']['rotation_vector_rad']!=[0.,0.,0.]):
            return
    else:
        return
    # A committed action follows this operation in the same authenticated
    # transcript. The matching simulation clock is evidence only on this rig.
    a=next((t['result'] for t in later['components'] if t['result'].get('attempt_id')),None)
    if (not a or not exact(a.get('operation_number'),n+1)
            or a['attempt_id']==r['attempt_id'] or a.get('status')!='completed'
            or a.get('partial') is not False or a.get('halted') is not False
            or not a.get('motion_readback') or a.get('dispatched') is False):
        return
    follow=a['motion_readback']
    if not g['sim_s']==follow['start_s']<follow['end_s']:
        return
    packet=display(parent,value,mode='older')
    child=packet['components'][0]
    fields=('intent','stages','actual_base','observation_before','surface_tracking',
            'motion_readback','elapsed','measured_base')
    facts={k:r[k] for k in fields if k in r}
    child['result']=dict(child['result'],**facts,stop_observed_s=g['sim_s'],
                         locked_at_stop=g['locked'],next_attempt=a['attempt_id'])
    return packet


def replace(run,bound,out):
    """Called only after raw parent, arguments and child receipts were matched."""
    later=None
    changed=[]
    for i,key,v in reversed(bound):
        if later and v.get('status')=='interrupted' and exact(v,json.loads(out[i]['content'])):
            packet=summary(run,key,v,later)
            if packet is not None:
                text=compact(packet)
                if len(text)<len(out[i]['content']):
                    out[i]=dict(out[i],content=text)
                    changed.append(key)
        if any(c['result'].get('attempt_id') for c in v.get('components',[])):
            later=v
    return changed

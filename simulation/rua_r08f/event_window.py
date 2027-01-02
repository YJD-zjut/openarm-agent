"""Historical readback only. Retain stopped commands and measured effects.

Compare StreamRUA brain._record_executed_action and PyRUA-Lean's preserved
prefix. Match the next measured operation before replacing a historical view.
No adjustment to the execution guard, operation/snapshot epochs or images.
"""
import json
from .cell_view import compact,display,eligible,exact


def stopped(run,value):
    if (value.get('status')!='interrupted' or value.get('execution_unknown') is not False
            or value.get('halted') is not False or len(value['components'])!=1):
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
        if (c['tool']!='execute_grasp_attempt' or r['stages']!=['approach'] or not motion
                or not motion['start_s']<motion['end_s']==g['sim_s']):
            return
        if r['reason']=='visual_target_changed':
            if r['surface_tracking']['last']['status']!='invalidated':
                return
        elif r['reason']=='wrist_visibility':
            w=r.get('wrist_evidence') or {}
            if (w.get('descent_started') is not False or not w.get('snapshot_id')
                    or not any(y.get('snapshot_id')==w['snapshot_id'] and y['camera']=='d435'
                               and y['sim_s']==g['sim_s'] for y in r.get('archived_frames',[]))):
                return
        else:
            return
    elif r.get('partial') is False:
        if (c['tool']!='execute_robot_action' or r['reason']!='ik_unreachable'
                or r['stages']!=[] or motion or r['actual_base']['translation_m']!=[0.,0.,0.]
                or r['actual_base']['rotation_vector_rad']!=[0.,0.,0.]):
            return
    else:
        return
    return r


def completed(value):
    if not eligible(value) or len(value['components'])!=1:
        return
    a=value['components'][0]['result']
    if (a.get('attempt_id') and a.get('status')=='completed' and a.get('partial') is False
            and a.get('halted') is False and a.get('motion_readback') and a.get('dispatched') is not False):
        return a


def summary(run,parent,value,later):
    # A measured approach can supersede the old view even when the wrist
    # inspection did not permit descent. A newer refusal with no movement cannot.
    a=stopped(run,later)
    r=stopped(run,value)
    if a and not r:
        r=completed(value)
        if (not r or r.get('stages')!=['relative']
                or value['components'][0]['tool']!='execute_robot_action'):
            return
        g=r.get('execution_guard_state') or {}
        if (g.get('locked') is not False or g.get('run_id')!=run
                or g['sim_s']!=r['motion_readback']['end_s']
                or not exact(g['operation_number'],r['operation_number'])):
            return
    if not a:
        a=completed(later)
    if not r or not a or not a.get('motion_readback'):
        return
    g=r['execution_guard_state']
    newer=a.get('execution_guard_state')
    if newer is not None and (newer.get('locked') is not False or newer.get('run_id')!=run):
        return
    follow=a['motion_readback']
    if (not exact(a.get('operation_number'),r['operation_number']+1)
            or a['attempt_id']==r['attempt_id'] or not g['sim_s']==follow['start_s']<follow['end_s']):
        return
    packet=display(parent,value,mode='older')
    child=packet['components'][0]
    fields=('intent','stages','actual_base','observation_before','surface_tracking',
            'motion_readback','elapsed','measured_base','actual_delta','wrist_evidence','archived_frames')
    facts={k:r[k] for k in fields if k in r}
    child['result']={**child['result'],**facts,'observed_end_s':g['sim_s'],
                     'locked_at_end':g['locked'],'next_attempt':a['attempt_id'],
                     'next_status':a['status']}
    return packet


def replace(run,bound,out):
    """Called only after raw parent, arguments and child receipts were matched."""
    later=None
    changed=[]
    for i,key,v in reversed(bound):
        if later:
            packet=summary(run,key,v,later)
            if packet is not None:
                text=compact(packet)
                shown=json.loads(out[i]['content'])
                if (len(text)<len(out[i]['content']) and (exact(v,shown) or
                        eligible(v) and exact(shown,display(key,v,mode='receipts')))):
                    out[i]=dict(out[i],content=text)
                    changed.append(key)
        if any(c['result'].get('attempt_id') for c in v.get('components',[])):
            later=v
    return changed


def measured_stop(run,value):
    """A stopped child can consume both time and an operation number.

    This is evidence of a new epoch, never a claim that the intended action
    succeeded. The partial parent itself remains in the original full view.
    """
    if (value.get('status')!='interrupted' or value.get('execution_unknown') is not False
            or value.get('halted') is not False or not value.get('components')):
        return
    from .journal import known
    if any(not known(x['result']) for x in value['components'][:-1]):
        return
    c=value['components'][-1]
    end=value['output'].get('stop') or {}
    r=c['result']
    g=r.get('execution_guard_state') or {}
    m=r.get('motion_readback') or {}
    n=r.get('operation_number')
    body=r.get('body_measurement') or {}
    if (end.get('id')==c['id'] and end.get('status')==r.get('status')=='stopped'
            and r.get('partial') is True and r.get('refresh_required') is True
            and r.get('halted') is False and not r.get('execution_unknown')
            and r.get('attempt_id') and r.get('stages') and g.get('locked') is False
            and g.get('run_id')==run and type(n) is int
            and exact(n,g.get('operation_number')) and exact(n,body.get('operation_number'))
            and m and m['start_s']<m['end_s']==g['sim_s']==body['sim_time']):
        return n


def retire(run,bound,out,changed):
    """Use ordinary older receipts for verified past observations at a partial stop.

    clearance_view has bound each tool call, its arguments and all children.
    Keep probe geometry, earlier requested targets, and negative search facts.
    Do not fold an unanswered request, a recall, or an unresolved failure.
    """
    from .cell_view import archived
    from .prior import concise
    marker=None
    for i,key,value in reversed(bound):
        if marker is None:
            marker=measured_stop(run,value)
            continue
        if not (eligible(value) or archived(value)):
            continue
        packet=json.loads(out[i]['content'])
        ordinary=display(key,value,mode='receipts')
        if key not in changed and not (exact(packet,value) or exact(packet,ordinary)):
            continue
        if len(packet.get('components',[]))!=len(value['components']):continue
        modified=False
        for old,view,shown in zip(value['components'],packet['components'],ordinary['components'],strict=True):
            original=old['result']
            n=original.get('operation_number')
            if (type(n) is not int or n>=marker or old['id']!=view['id'] or old['tool']!=view['tool']
                    or not (exact(old,view) or exact(shown,view))):
                continue
            if old['tool']!='get_robot_snapshot' and not original.get('attempt_id'):
                continue
            summary=concise(original,old['id'])
            for k in ('stages','intent','observation_before','actual_base','support_map','body_only_samples',
                      'surface_tracking','wrist_evidence'):
                if k in original:summary[k]=original[k]
            if len(compact(summary))<len(compact(view['result'])):
                view['result']=summary
                modified=True
        if not modified:continue
        packet['full_receipt']=key
        text=compact(packet)
        if len(text)<len(out[i]['content']):
            out[i]=dict(out[i],content=text)
            if key not in changed:changed.append(key)

"""Project historical no-motion refusals only after matching public FK.

A recorded stop may advance an operation number with zero elapsed time.
The next attempt or photograph need not be a new notebook program. No
current receipt, camera token, safety decision or executed command changes.
"""
import math
from .cell_view import archived, exact
from .journal import known
from .rolling_window import measured,sample


def stationary(run,parent):
    """Cross-check independent public fields, including the ending guard.

    This is evidence about arm motion only. It cannot establish object rest,
    what is in the hand, or whether a different plan would succeed.
    """
    if (not known(parent) or parent.get('status')!='interrupted'
            or parent.get('execution_unknown') is not False or parent.get('halted') is not False
            or not parent.get('components') or parent.get('error')):
        return
    *reads,c=parent['components']
    r=c['result']
    stop=parent['output'].get('stop',{})
    if (c['tool']=='execute_robot_action' and not reads):
        if (r.get('reason') not in ('ik_unreachable','planned collision')
                or r.get('intent',{}).get('action')!='move_relative'
                or not exact(r.get('measured_base'),dict(frame='base',unit='m',
                          delta_x=0.,delta_y=0.,delta_z=0.))):
            return
    elif not archived(parent) or any(x['tool']!='get_robot_snapshot' for x in reads):
        return
    old=measured(r)
    if (not old or not known(r) or r.get('error') or r.get('partial') is not False
            or r.get('halted') is not False or not r.get('attempt_id') or r.get('motion_readback')
            or r.get('refresh_required') is not True or r.get('stages')!=[] or c.get('images')!=0
            or r.get('status')!='stopped' or stop.get('status')!='stopped' or stop.get('id')!=c['id']
            or not exact(r.get('actual_base'),dict(frame='base',translation_m=[0.]*3,rotation_vector_rad=[0.]*3))
            or not exact(r.get('intent',{}).get('after_operation'),old[0]-1)):
        return
    g=r.get('execution_guard_state') or {}
    enc=g.get('body_measurement') or {}
    if (g.get('locked') is not False or g.get('executed') is not False
            or g.get('new_capture') is not False or g.get('dispatch_authorization') is not None
            or any(p.get('run_id')!=run or not exact(p.get('operation_number'),old[0])
                   or not exact(p.get('sim_s'),old[1]) for p in (g,enc))):
        return
    body=r.get('body') or {}
    tcp=body.get('end_tcp')
    joints=enc.get('joint_state',{}).get('position')
    slider=r.get('measured_slider_m')
    if (not tcp or len(tcp)!=4 or any(len(row)!=4 for row in tcp)
            or body.get('stage_errors')!=[] or not joints
            or not exact(tcp,body.get('start_tcp')) or not exact(tcp,enc.get('tcp_pose',{}).get('T_base_tcp'))
            or not exact(slider,body.get('slide_m')) or not exact(slider,joints[-1])
            or not all(type(x) in (int,float) and math.isfinite(x) for x in joints+sum(tcp,[]))):
        return
    for i,k in enumerate('xyz'):
        if not exact([row[i] for row in tcp[:3]],r['body_measurement']['tcp_axes_in_base'].get(k)):
            return
    return old


def before_write(parent,old):
    # This sample is earlier than the write, never a post-write credential.
    if not old or len(parent['components'])!=2:
        return
    read,write=parent['components']
    snap=read['result']
    r=write['result']
    if (read['tool']=='get_robot_snapshot' and known(snap) and not snap.get('error')
            and not snap.get('attempt_id') and not snap.get('refresh_required')
            and snap.get('snapshot_id')==r['intent'].get('snapshot_id')
            and exact(snap.get('measured_slider_m'),r['measured_slider_m'])
            and exact(snap.get('tcp_position_base_m'),{k:row[3] for k,row in zip('xyz',r['body']['end_tcp'])})
            and exact((snap.get('body_measurement') or {}).get('tcp_axes_in_base'),
                      r['body_measurement']['tcp_axes_in_base'])
            and exact(sample(read),(old[0]-1,old[1]))):
        return old[0]-1,old[1]


def follows(first,last,prior,newer):
    if (not first or not last or first[0]+1!=last[0] or not exact(first[1],last[1])):
        return False
    a,b=(p['components'][-1]['result'] for p in (prior,newer))
    return (a['attempt_id']!=b['attempt_id'] and exact(a['body'],b['body'])
            and exact(a['execution_guard_state']['body_measurement']['joint_state'],
                      b['execution_guard_state']['body_measurement']['joint_state']))

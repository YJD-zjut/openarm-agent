"""Verified observations can supersede detailed past actuator packets.

As with OpenHands' rolling view, keep the transcript and update the view.
No generated memory, request reset or physical permission. Only public
snapshot, FK and encoder data are used to establish a later measurement.
"""
import math
import json
from .cell_view import EXPLICIT,archived,compact,display,eligible,exact
from .event_window import measured_stop
from .prior import concise


def measured(r):
    body=r.get('body_measurement') or {}
    n=r.get('operation_number')
    t=body.get('sim_time')
    if (type(n) is int and n>=0 and exact(n,body.get('operation_number'))
            and type(t) in (int,float) and math.isfinite(t) and t>=0):
        return n,t


def observation(packet):
    if not eligible(packet) or packet.get('halted') is not False or packet.get('execution_unknown') is not False:
        return
    # A query can precede a write in the same program. Do not use an
    # intervening snapshot as evidence of the state following that write.
    for c in reversed(packet['components']):
        r=c['result']
        if r.get('attempt_id') or r.get('refresh_required'):
            return
        if c['tool']!='get_robot_snapshot':
            continue
        return sample(c)


def sample(c):
    r=c['result']
    s=measured(r)
    clock=r.get('clock') or {}
    slider=r.get('measured_slider_m')
    p=r.get('tcp_position_base_m') or {}
    if (s and clock.get('source')=='simulation' and exact(s[1],clock.get('sample_s'))
            and r.get('snapshot_id') and c.get('images')==2
            and all(type(x) in (int,float) and math.isfinite(x)
                    for x in (slider,p.get('x'),p.get('y'),p.get('z')))):
        return s
    return


def relative_error(c):
    # The closed-loop backend records a pose residual on a successful
    # relative move. Check it using the same measured delta and full request.
    from openarm_mcp.action_effect import residual
    r=c['result']
    item=r.get('error')
    if (c['tool']!='execute_robot_action' or r.get('status')!='completed'
            or r.get('stages')!=['relative'] or not isinstance(item,dict)
            or r.get('reason') or not r.get('actual_delta') or not r.get('motion_readback')
            or r.get('intent',{}).get('action')!='move_relative'):
        return False
    try:
        return exact(item,residual(r['intent'],r['actual_delta']))
    except (KeyError,TypeError,ValueError,ArithmeticError):
        return False


def confirmed(run,parent,*,residuals=False):
    if (parent.get('halted') is not False or parent.get('execution_unknown') is not False
            or not parent.get('components') or parent.get('error')):
        return
    # Do not elide any component of an explicit recall, uncertain batch or
    # mixed motion program. Read components preceding a write stay intact.
    children=parent['components']
    if any(c['tool'] in EXPLICIT or (c['result'].get('error') and not
           (residuals and c is children[-1] and relative_error(c))) or
           (c is not children[-1] and c['result'].get('attempt_id')) for c in children):
        return
    r=children[-1]['result']
    old=measured(r)
    if (not old or not r.get('attempt_id') or r.get('execution_unknown')
            or r.get('halted') is not False or r.get('dispatched') is False):
        return
    g=r.get('execution_guard_state')
    if g is not None and (g.get('locked') is not False or g.get('run_id')!=run
            or not exact(old[0],g.get('operation_number')) or not exact(old[1],g.get('sim_s'))):
        return
    m=r.get('motion_readback')
    if not m:
        a=r.get('actual_base') or {}
        if (archived(parent) and g and parent['output']['stop'].get('status')=='stopped'
                and a.get('translation_m')==[0.,0.,0.] and a.get('rotation_vector_rad')==[0.,0.,0.]):
            return old
        return
    if (not m['start_s']<m['end_s'] or not exact(m['end_s'],old[1]) or not r.get('stages')):
        return
    if ((r.get('status')=='completed' and r.get('partial') is False and eligible(parent))
            or measured_stop(run,parent)==old[0]):
        return old


def roll(run,bound,out,changed,*,linked=False,residuals=False):
    """Called inside clearance_view after receipt, child and call binding.

    Keep the immediately delivered response, previous task indexes, images
    and all parent outputs. A later observation must advance physical time or
    operation count without reversing either. Never compress on turn count.
    """
    if linked:
        from .linked_window import before_write,follows,stationary
    later=next_stop=newer=None
    for i,key,value in reversed(bound):
        after=later
        cut=observation(value)
        stopped=None
        if linked:
            stopped=stationary(run,value)
            if follows(stopped,next_stop,value,newer):
                after=next_stop
            next_stop,newer=stopped,value
            if stopped:
                cut=before_write(value,stopped)
        if cut is not None:
            later=cut
        if after is None or key in changed or (cut and not stopped):
            continue
        if linked and archived(value) and not stopped:
            continue
        old=stopped or confirmed(run,value,residuals=residuals)
        if not old or old==after or old[0]>after[0] or old[1]>after[1]:
            continue
        packet=json.loads(out[i]['content'])
        if not (exact(packet,value) or eligible(value) and exact(packet,display(key,value,mode='receipts'))):
            continue
        c=packet['components'][-1]
        r=value['components'][-1]['result']
        brief=concise(r,c['id'])
        for k in ('stages','intent','observation_before','actual_base','support_map','body_only_samples',
                  'surface_tracking','wrist_evidence','archived_frames','elapsed','placement_bound','landing_observation'):
            if k in r:brief[k]=r[k]
        if residuals and relative_error(value['components'][-1]):
            brief['actual_delta']=r['actual_delta']
        if stopped and not archived(value):
            brief['tcp_position_base_m']={k:row[3] for k,row in zip('xyz',r['body']['end_tcp'])}
        brief['observed_end_s']=old[1]
        if r.get('execution_guard_state') is not None:brief['locked_at_end']=False
        c['result']=brief
        packet['full_receipt']=key
        text=compact(packet)
        if len(text)<len(out[i]['content']):
            out[i]=dict(out[i],content=text)
            changed.append(key)

"""Projection of physical receipts scoped to current task. No task or object inference."""
from r03f_history_effect import from_history
from rua_r05.motion_history import comparison


def episodes(history,start,task_id,state_id):
    if not task_id or type(start)!=int or not 0<=start<len(history):return None
    if start and (history[start].get('role')!='assistant' or history[start].get('tool_calls')
                  or start+1>=len(history) or history[start+1].get('role')!='user'):
        return None
    seq=list(from_history(history[start:]).values())
    if not seq or (seq[-1].get('body') or {}).get('id')!=state_id:return None
    samples=[]
    for i,r in enumerate(seq):
        fb=r['physical_feedback']
        body=r.get('body') or {}
        if (body.get('locked') is not False or body.get('status')!='confirmed'
                or fb.get('stop') in (None,'unknown') or fb.get('end_step')!=body.get('steps')
                or fb.get('end_s')!=body.get('time') or r.get('status') not in ('motion_completed','partial')):
            return None
        delta=None
        if i:
            pair=comparison(seq[i-1:i+1])
            # A jaw-only receipt has no accepted state ID. Preserve both
            # endpoint facts but never invent the intervening displacement.
            delta=pair['tcp_delta_world_m'] if pair else None
        req=fb['request']
        samples.append([r['execution'],body['steps'],req['name'],req['args'].get('command'),
                        r['status'],body['eef'],delta,body['contact_checks']])
    return dict(goal=task_id,latest_state=state_id,
        scope='This task only. Measured TCP endpoints and contact summaries, not object identity, object displacement, continuous grip, task outcome or commands.',
        fields=['execution','step','request','jaw_command','status','world_tcp_m','tcp_change_m','contact'],
        samples=samples)


def project(session,wire):
    from harness01.context import compact
    from r01_v2_count import count
    from r04b_window import room,WINDOW,SLACK
    import json
    ms=wire['messages']
    if (session.diagnostic or session.readonly or session.unknown or session.log.inflight
            or len(ms)<3 or ms[2]['role']!='user'
            or not str(ms[2]['content']).startswith('Historical references (not active instructions).')):
        return wire
    evidence=episodes(session.history,getattr(session,'goal_history_start',0),
                      session.active_task_event,session.current()['id'])
    if not evidence:return wire
    note=json.dumps(evidence,separators=(',',':'),allow_nan=False)
    head=dict(ms[2],content=note+'\n'+ms[2]['content'])
    candidate=dict(wire,messages=[*ms[:2],head,*ms[3:]])
    n=count(dict(compact(candidate),max_tokens=4096))
    selected=n+4096+SLACK<=WINDOW
    session.event('task_endpoint_projection',selected=selected,task=evidence['goal'],
                  executions=[x[0] for x in evidence['samples']],tokens_if_used=n)
    return dict(candidate,max_tokens=room(n)) if selected else wire

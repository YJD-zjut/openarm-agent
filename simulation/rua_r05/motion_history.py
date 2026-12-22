"""Optional measured boundary comparison. No inference of payload displacement."""
import json
from math import isfinite


def comparison(receipts):
    # Use adjacent actual receipts only. Do not span an intervening unmeasured action.
    if len(receipts)<2:
        return
    a,b=receipts[-2:]
    for r in (a,b):
        state=r.get('body') or {}
        observation=r.get('physical_feedback') or {}
        if (not r.get('execution') or not isinstance(observation.get('request'),dict) or
            not observation['request'].get('name') or not isinstance(observation.get('accepted'),dict) or
            not isinstance(state.get('contact_checks'),dict) or not state.get('id') or
            type(state.get('steps')) is not int or type(state.get('time')) not in (int,float) or
            not isfinite(state['time']) or r.get('status') not in ('motion_completed','partial') or
            observation.get('stop') in (None,'unknown') or state.get('status')!='confirmed' or
            state.get('locked') is not False or observation.get('end_step')!=state.get('steps') or
            observation.get('end_s')!=state.get('time') or
            not isinstance(state.get('eef'),list) or len(state['eef'])!=3 or
            not all(type(x) in (int,float) and isfinite(x) for x in state['eef'])):
            return
    start,end=a['body'],b['body']
    info=b['physical_feedback']
    if (a['execution']==b['execution'] or start['id']==end['id'] or info['accepted'].get('state_id')!=start['id'] or
        info.get('start_step')!=start['steps'] or info.get('start_s')!=start['time'] or
        end['steps']<=start['steps'] or end['time']<=start['time']):
        return
    def sample(r):
        s=r['body']
        return dict(execution=r['execution'],action=r['physical_feedback']['request']['name'],
                    status=r['status'],step=s['steps'],sim_s=s['time'],
                    tcp_world_m=s['eef'],contact=s['contact_checks'])
    return dict(scope='Historical adjacent measured TCP endpoints only. Not object motion, continuous retention or current authorization.',
                start=sample(a),end=sample(b),
                tcp_delta_world_m=[x-y for x,y in zip(end['eef'],start['eef'])])


def expand(session,wire,history):
    from harness01.context import compact
    from r01_v2_count import count
    from r04b_window import room,WINDOW,SLACK
    from r03f_history_effect import from_history
    if session.readonly or session.unknown or session.diagnostic:
        return wire
    ms=wire['messages']
    if len(ms)<3 or ms[2].get('role')!='user':
        return wire
    text=ms[2].get('content')
    if not isinstance(text,str) or not text.startswith('Historical directory only.'):
        return wire
    receipts=list(from_history(history).values())
    if not receipts or (receipts[-1].get('body') or {}).get('id')!=session.log.id+str(session.log.op):
        return wire
    pair=comparison(receipts)
    if pair is None:
        return wire
    # Leave the optional current-capture sheet last and unmodified.
    title,sep,suffix=text.partition('\n')
    note=title+'\n'+json.dumps(pair,separators=(',',':'),allow_nan=False)+sep+suffix
    candidate=dict(wire,messages=[*ms[:2],dict(ms[2],content=note),*ms[3:]])
    n=count(dict(compact(candidate),max_tokens=4096))
    selected=n+4096+SLACK<=WINDOW
    session.event('motion_projection',selected=selected,prompt_if_used=n,
                  start=pair['start']['execution'],end=pair['end']['execution'])
    return dict(candidate,max_tokens=room(n)) if selected else wire

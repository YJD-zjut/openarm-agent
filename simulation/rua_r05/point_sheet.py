"""Optional compact reprojection of previous reads on the live capture only."""
import json


def project(wire,history,snapshot):
    if not snapshot:return wire
    sid,state=snapshot['snapshot_id'],snapshot['state_id']
    ms=wire['messages']
    if len(ms)<3 or ms[2]['role']!='user' or not str(ms[2]['content']).startswith(('Historical directory only.','Historical references (not active instructions).')):
        return wire
    present={m['tool_call_id'] for m in ms if m['role']=='tool'}
    calls={c['id']:c['function'] for m in history if m['role']=='assistant'
           for c in m.get('tool_calls') or [] if c['function']['name']=='surface_point'}
    rows=[]
    for i,m in enumerate(history):
        if m['role']!='tool':continue
        k=m['tool_call_id']
        if k not in calls or k in present:continue
        v=json.loads(m['content'])
        if not isinstance(v,dict) or v.get('status')!='read' or v.get('state_id')!=state:continue
        q=v.get('query')
        if not q or q.get('snapshot_id')!=sid or q!=json.loads(calls[k]['arguments']):continue
        fields=('measured_sim_s','world_m','valid_3x3','edge_or_missing','depth_span_m','quality')
        if all(f in v for f in fields):
            rows.append([i,q['camera'],q['x'],q['y'],*[v[f] for f in fields]])
    if not rows:return wire
    sheet=dict(snapshot_id=sid,state_id=state,
               scope='Historical reads on this capture only. Surface points, not object identities or grasp centers.',
               columns=['recall_index','camera','x','y',*fields],rows=rows)
    head=dict(ms[2],content=ms[2]['content']+'\n'+json.dumps(sheet,separators=(',',':'),allow_nan=False))
    return dict(wire,messages=[*ms[:2],head,*ms[3:]])


def expand(session,wire,history):
    from harness01.context import compact
    from r01_v2_count import count
    from r04b_window import room
    if session.readonly or session.unknown:return wire
    candidate=project(wire,history,session.snapshot)
    if candidate is wire:return wire
    n=count(dict(compact(candidate),max_tokens=4096))
    # Keep the inherited 4096 response reservation. Never reduce access to the
    # last round, change tool authority or refuse a request for lack of space.
    from r04b_window import WINDOW,SLACK
    used=n+4096+SLACK<=WINDOW
    session.event('surface_projection',selected=used,prompt_if_used=n,
                  previous_room=wire['max_tokens'],snapshot=session.snapshot['snapshot_id'])
    return dict(candidate,max_tokens=room(n)) if used else wire

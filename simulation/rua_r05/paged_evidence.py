"""Optional, past-only rendering of tool receipts; no executor or world access."""
import json
from r03f_history_effect import keep,from_history

def append(w,history):
    ms=w['messages']
    if len(ms)<3 or ms[2].get('role')!='user':return w
    text=ms[2]['content']
    if not isinstance(text,str) or not text.startswith('Historical directory only.'):return w
    records=from_history(history)
    if not records:return w
    refs=[dict(execution=k,status=r['status']) for k,r in records.items()]
    dummy=dict(messages=[{}, {}, dict(role='user',content='Historical references record. '+json.dumps(refs))])
    projected=keep(dummy,records)['messages'][2]['content'].partition('record. ')[2]
    header,sep,tail=text.partition('\n')
    note=header+'\nHistorical execution boundaries for this goal only. TCP/contact samples, not object identity, current state or task verdict. '+projected+sep+tail
    return dict(w,messages=[*ms[:2],dict(ms[2],content=note),*ms[3:]])


def expand(session,wire,history):
    from harness01.context import compact
    from r01_v2_count import count
    from r04b_window import WINDOW,SLACK,room
    start=getattr(session,'goal_history_start',0)
    if type(start) is not int or not 0<=start<=len(history):
        raise ValueError('invalid goal history boundary')
    selected=append(wire,history[start:])
    if selected is wire:
        return wire
    n=count(dict(compact(selected),max_tokens=4096))
    fits=n+4096+SLACK<=WINDOW
    session.event('task_boundary_projection',selected=fits,prompt=n,history_start=start,
                  goal=getattr(session,'active_task_event',None))
    return dict(selected,max_tokens=room(n)) if fits else wire

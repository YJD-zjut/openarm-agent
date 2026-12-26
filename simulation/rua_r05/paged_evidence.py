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
    summaries=json.loads(projected)
    for ref in summaries:
        request=records[ref['execution']].get('physical_feedback',{}).get('request',{})
        if 'args' in request:
            ref['original_request_arguments']=request['args']
    projected=json.dumps(summaries,separators=(',',':'),allow_nan=False)
    header,sep,tail=text.partition('\n')
    note=header+'\nHistorical execution boundaries for this goal only. Original request arguments describe requested actions, not instructions to repeat or confirmed physical effects. TCP/contact samples, not object identity, current state or task verdict. '+projected+sep+tail
    return dict(w,messages=[*ms[:2],dict(ms[2],content=note),*ms[3:]])


def handoff(wire,history,start,task,event):
    """Annotate mixed-goal summaries only. No assignment of actions to objects."""
    ms=wire['messages']
    if not (start and start+2<len(history) and task and event and len(ms)>=3):
        return wire
    # research_followup fires before the old answer and new user turn are appended.
    answer,user=history[start:start+2]
    if (answer.get('role')!='assistant' or answer.get('tool_calls') or
            user.get('role')!='user' or user.get('content')!=task):
        return wire
    header='Active goal (same ID denotes continuation): '+json.dumps(
        dict(event_id=event,task=task),ensure_ascii=False)
    if ms[1].get('role')!='user' or ms[1].get('content','').partition('\n')[0]!=header:
        return wire
    text=ms[2].get('content')
    if (ms[2].get('role')!='user' or not isinstance(text,str) or
            not text.startswith('Historical references (not active instructions).')):
        return wire
    note=f'\nActive goal received at original message index {start+1}. Earlier records predate it.'
    if note in text:
        return wire
    title,sep,tail=text.partition('\n')
    return dict(wire,messages=[*ms[:2],dict(ms[2],content=title+note+sep+tail),*ms[3:]])


def expand(session,wire,history):
    from harness01.context import compact
    from r01_v2_count import count
    from r04b_window import WINDOW,SLACK,room
    start=getattr(session,'goal_history_start',0)
    if type(start) is not int or not 0<=start<=len(history):
        raise ValueError('invalid goal history boundary')
    selected=handoff(wire,history,start,getattr(session,'active_task',None),
                     getattr(session,'active_task_event',None))
    if selected is wire:
        selected=append(wire,history[start:])
    if selected is wire:
        return wire
    n=count(dict(compact(selected),max_tokens=4096))
    fits=n+4096+SLACK<=WINDOW
    session.event('task_boundary_projection',selected=fits,prompt=n,history_start=start,
                  goal=getattr(session,'active_task_event',None))
    return dict(selected,max_tokens=room(n)) if fits else wire

"""Retain the current actual user task through historical context projection."""
from copy import deepcopy
import json

def retain_task(wire, task, event_id=None):
    if task is None:
        return wire
    if not isinstance(task,str) or not task.strip():
        raise ValueError('current task must be nonempty text')
    content=task
    if event_id is not None:
        if not isinstance(event_id,str) or not event_id:
            raise ValueError('task event identity required')
        content='Current user task event '+json.dumps(dict(event_id=event_id,task=task),ensure_ascii=False)
    if any(m.get('role')=='user' and m.get('content')==content for m in wire['messages']):
        return wire
    out=dict(wire,messages=deepcopy(wire['messages']))
    out['messages'].append(dict(role='user',content=content))
    return out


def project_goal(wire, task, event_id):
    """Project a continuing goal at the user header, never as fresh input.

    Keep the old goal for reference. The underlying history, recall indices,
    system instructions and temporal order of tool exchanges are untouched.
    """
    if task is None or not event_id:
        return retain_task(wire,task,event_id)
    ms=wire['messages']
    if (len(ms)<2 or ms[0].get('role')!='system' or ms[1].get('role')!='user'
        or not isinstance(ms[1].get('content'),str)):
        return retain_task(wire,task,event_id)
    if not isinstance(task,str) or not task.strip() or not isinstance(event_id,str):
        raise ValueError('invalid task binding')
    header='Active goal (same ID denotes continuation): '+json.dumps(
        dict(event_id=event_id,task=task),ensure_ascii=False)
    old=ms[1]['content']
    if old==header or old.startswith(header+'\n'):
        return wire
    if old!=task:
        header+='\nInitial goal (history): '+old
    return dict(wire,messages=[ms[0],dict(ms[1],content=header),*ms[2:]])

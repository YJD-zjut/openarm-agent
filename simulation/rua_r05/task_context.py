"""Retain the current actual user task through historical context projection."""
from copy import deepcopy

def retain_task(wire, task):
    if task is None:
        return wire
    if not isinstance(task,str) or not task.strip():
        raise ValueError('current task must be nonempty text')
    if any(m.get('role')=='user' and m.get('content')==task for m in wire['messages']):
        return wire
    out=dict(wire,messages=deepcopy(wire['messages']))
    out['messages'].append(dict(role='user',content=task))
    return out

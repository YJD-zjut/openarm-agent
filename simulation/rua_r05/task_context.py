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

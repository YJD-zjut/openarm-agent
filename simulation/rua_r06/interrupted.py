"""Public receipt projection. Replay is offline, without control or inference."""
import hashlib
import json
from pathlib import Path
import re
from rua_r05.archive_prompt import restricted


def project(wire, event, *, include_residual=False):
    if event.get('kind') != 'isolated' or event.get('physical_stop') != 'not established':
        return wire
    r = event.get('receipt') or {}
    key = r.get('execution')
    if not isinstance(key, str) or not re.fullmatch('[0-9a-f]{32}/[1-9][0-9]*', key):
        return wire
    body = r.get('body') or {}
    steps = r.get('steps')
    reason=r.get('reason')
    if (r.get('status'), r.get('stage')) != ('interrupted','partial'):
        return wire
    if reason!='contact_latch' and not (include_residual and reason=='endpoint_residual'):
        return wire
    if (type(steps) is not int or steps < 0 or type(body.get('steps')) is not int
            or steps != body['steps'] or body.get('locked') is not True
            or body.get('status') != 'confirmed' or not restricted(wire)):
        return wire
    ms = wire['messages']
    if not ms or ms[0]['role'] != 'system' or not isinstance(ms[0]['content'], str):
        return wire
    label = (f'\nDispatch {key}: interrupted ({reason}), session total {steps} steps. '
             'Physical stop not established. Historical reads only. No further commands.')
    if label in ms[0]['content']:
        return wire
    return dict(wire, messages=[dict(ms[0], content=ms[0]['content']+label), *ms[1:]])


def replay(root):
    from rua_r06.reconcile import lines, check
    log, = root.glob('?'*32+'.jsonl')
    events = lines(log)
    check(events[-1]['kind']=='end' and events[-1]['unknown'] is False and events[-1]['locked'] is True,'terminal')
    event, = [x for x in events if x['kind']=='isolated']
    key = event['receipt']['execution']
    audit = lines(root/"control/audit.jsonl")
    op = audit[-1]["receipt"]
    check(op["execution"] == key and op["status"] == "interrupted" and op["first"]["reason"] == "unbound"
          and sum(x["receipt"]["steps"] for x in audit) == event["receipt"]["steps"], "final audit")
    rows=[]
    for e in events[events.index(event)+1:]:
        if e['kind']!='preflight':
            continue
        raw=(root/f"{e['turn']}.wire").read_bytes()
        check(hashlib.sha256(raw).hexdigest()==e['wire'],'wire')
        w=json.loads(raw)
        x=project(w,event)
        check(x is not w and x['messages'][1:]==w['messages'][1:] and x['tools']==w['tools'],'projection')
        rows.append([e['turn'],key in json.dumps(w['messages']),key in x['messages'][0]['content']])
    return dict(run=root.name, execution=key, turns=len(rows), before=sum(r[1] for r in rows),
                after=sum(r[2] for r in rows), rows=rows, scope='offline id visibility only')


if __name__=='__main__':
    import sys
    print(json.dumps(replay(Path(sys.argv[1]))))

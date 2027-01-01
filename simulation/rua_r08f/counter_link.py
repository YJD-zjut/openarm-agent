"""Offline follow-up on F128-131. None as a reference cannot test view identity."""
from hashlib import sha256
import json
from pathlib import Path


def checked(path, digest):
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=digest:
        raise ValueError(path)
    return json.loads(raw)


def links(tag):
    root=Path('runs/r08-jobs/R08OF'+tag+'/requests')
    folder=Path(__file__).parent/('F'+tag)
    report=json.loads((folder/'report.json').read_bytes())
    rows=[]
    for i,t in enumerate(report['turns']):
        q=checked(root/f'{i}.wire',t['sent'])
        reply=checked(root/f'{i}.raw',t['raw'])['choices'][0]['message']
        claim,=reply['tool_calls']
        f=claim['function']
        args=json.loads(f['arguments'])
        if i==0:
            if f['name']!='get_robot_snapshot' or args:
                raise ValueError('no matching snapshot proposal')
            prior=claim['id']
            match=None
        else:
            received,=[m for m in q['messages'] if m.get('tool_call_id')==prior]
            status=json.loads(received['content'])
            match=bool(status['snapshot_id'] and status['snapshot_id']==args['snapshot_id'])
            if not match or status['operation_number']!=1:
                raise ValueError('snapshot or operation')
        rows.append(dict(tag=tag,turn=i,name=f['name'],matches_snapshot=match))
    return rows


if __name__=='__main__':
    print(json.dumps([r for tag in ('128','129','130','131') for r in links(tag)],indent=1))

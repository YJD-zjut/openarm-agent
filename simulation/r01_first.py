"""Single-use fixed prefix. Invoke only after the R01 start decision."""
import hashlib
import json
from pathlib import Path
from r01_deadline import TimedWitness
from r01_short import view
from r01_deadline import TimedSession as Session
from r01_api import resolve


class First(TimedWitness):
    worker_flags=('--r01-first',)


def main():
    root=Path('../../R01/first')
    for path,expected in json.loads((root/'inputs.json').read_text()).items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=expected:
            raise RuntimeError(path)
    args=json.loads((root/'intent.json').read_text())
    expected=json.loads((root/'command.json').read_text())
    (root.parent/'first-attempt').touch(exist_ok=False)
    arm=First(dict(fixture14=3302,initial=0))
    try:
        session=Session(arm,'fixed-prefix','deterministic',64)
        try:
            before=session.current()
            start=json.loads((root/"start.json").read_text())
            if any(arm.data[k].tolist()!=v for k,v in start.items()):
                raise RuntimeError("frozen start changed")
            if before['steps']!=10 or before['locked']:
                raise RuntimeError('initial state')
            target=resolve(args,before,session.snapshot)
            if dict(xyz=target['xyz'],quat=target['quat'])!=expected:
                raise RuntimeError('command mismatch')
            messages=[view(session)]
            result=session.call('move1','move',args,before['id'])
            if result['status']!='motion_completed':
                raise RuntimeError(result)
            fresh=session.call('observe1','observe',{},session.current()['id'])
            if fresh['status']!='read' or fresh['body']!=result['body']:
                raise RuntimeError('observation mismatch')
            for cid,name,values,reply in [('move1','move',args,result),('observe1','observe',{},fresh)]:
                messages.append(dict(role='assistant',tool_calls=[dict(id=cid,type='function',
                    function=dict(name=name,arguments=json.dumps(values)))]))
                messages.append(dict(role='tool',tool_call_id=cid,content=json.dumps(reply)))
            messages.append(view(session))
            (arm.run/'offline.wire').write_text(json.dumps(dict(messages=messages)))
        finally:
            session.close()
    finally:
        arm.close()


if __name__=='__main__':
    main()

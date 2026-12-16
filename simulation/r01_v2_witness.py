"""One deterministic connection witness, only after independent clearance."""
import json
import hashlib
from pathlib import Path
import numpy as np
from r01_first import First, Session
from r01_short import view
from r01_v2_plan import ROOT, prompt, request
from r01_v2_protocol import VIEWS
from r01_v2_live import render
START=ROOT.parent/"first"


def capture(session):
    arm=session.arm
    step=session.current()['steps']
    packet=arm.i-1
    state=np.load(arm.run/f'optical-{packet}.npy')
    if not np.isclose(state[0],session.current()['time']):
        raise RuntimeError('state clock mismatch')
    for color in ('red','blue'):
        optical=render(state,color,True)
        original=arm.data
        try:
            arm.data=dict(original,**optical)
            wire=request(prompt(view(session)['content'][1:]),[])
            (arm.run/f'{step}-{color}.wire').write_text(json.dumps(wire))
        finally:
            arm.data=original


class Witness(First):
    worker_flags=('--r01-v2-witness',)


if __name__=='__main__':
    for path,expected in json.loads((START/'inputs.json').read_text()).items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=expected:
            raise RuntimeError(path)
    (ROOT.parent/'v2-connection-attempt').touch(exist_ok=False)
    arm=Witness(dict(fixture14=3302,initial=0))
    try:
        session=Session(arm,'v2-connection','deterministic',118)
        try:
            if any(arm.data[k].tolist()!=v for k,v in json.loads((START/'start.json').read_text()).items()):
                raise RuntimeError('initial mismatch')
            capture(session)
            for name in ('A','B'):
                result=session.call(name,'move',VIEWS[name],session.current()['id'])
                if result['status']!='motion_completed':
                    raise RuntimeError(result)
                obs=session.call('observe'+name,'observe',{},session.current()['id'])
                if obs['status']!='read' or obs['body']!=result['body']:
                    raise RuntimeError('observation mismatch')
                capture(session)
        finally:
            session.close()
    finally:
        arm.close()

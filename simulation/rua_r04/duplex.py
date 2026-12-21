"""R04-03/06/08M, explicitly controlled two-decision comparison.
The developer owns the prefix and observation times. No model action is inferred
from text. Only the simulation thread can dispatch. A stale proposal stays inert.
"""
import base64
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic_ns

import numpy as np
from PIL import Image
from backend import put
from rua_g2.service import Native,PROFILE
from rua_r04.carry import Carry, Timed, create, emit, proposal, SHIFT

CASES={f'X{11+i}':pair for i,pair in enumerate(
    (change,mode) for change in ('signal','incidental','same') for mode in ('live','serial','paused'))}
TOOL=dict(type='function',function=dict(name='shift_world',description=
    'Propose one TCP displacement in world metres after the lift. Maintain orientation.',parameters=SHIFT))
TASK=('After the pickup, shift the held cube horizontally by 30 mm. Use the colour of the separate '
      'cylinder on the table as the signal. Green means negative world X. Red means positive world X. '
      'Ignore the colour of the cube. Do not release. Use the latest images. '
      'Propose one shift_world tool call or abstain in text.')


def image_packet(folder,frame):
    path=folder/'stream'/frame['file']
    raw=path.read_bytes()
    if 'sha256:'+sha256(raw).hexdigest()!=frame['evidence']:raise ValueError('evidence')
    with np.load(BytesIO(raw)) as f:
        if int(f['capture_ns'])!=frame['captured_ns'] or json.loads(str(f['body']))['state_id']!=frame['state_id']:
            raise ValueError('source')
        buf=BytesIO()
        Image.fromarray(f['rgb']).save(buf,format='PNG')
    return dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()))


def decide(folder,pair,turn,prior):
    # Receives no sim object, condition, geometry owner or evaluation labels.
    if len(pair)!=2 or pair[0]['state_id']!=pair[1]['state_id'] or [f['camera'] for f in pair]!=['d415','d435']:
        raise ValueError('pair')
    received=monotonic_ns()
    phase='Before pickup. Your proposal will remain pending.'
    if turn==2:
        phase=('New images taken during the pickup. The previous proposal is unexecuted: '+
               json.dumps(prior)+'. Issue your current tool call even if unchanged, or abstain in text.')
    content=[image_packet(folder,f) for f in pair]
    req=dict(profile=PROFILE,model='qwen4',temperature=0,reasoning_effort='low',tools=[TOOL],messages=[
        dict(role='system',content='OpenArm simulation. Chest then wrist. '+phase),
        dict(role='user',content=TASK),dict(role='user',content=content)])
    wire=folder/f'{turn}.request.json'
    put(wire,req)
    start=monotonic_ns()
    reply=Native(32768)(req)
    end=monotonic_ns()
    put(folder/f'{turn}.response.json',reply)
    record=dict(turn=turn,received_ns=received,start_ns=start,end_ns=end,
                client=reply.get('client_request_id'),bridge=reply.get('bridge_request_id'),
                evidence=[f['evidence'] for f in pair],wire=sha256(wire.read_bytes()).hexdigest(),
                error=reply.get('error'),call=None)
    if not reply.get('error'):
        try:
            choice,=reply['choices']
            calls=choice['message'].get('tool_calls') or []
            if calls:
                c,=calls
                if c['function']['name']!='shift_world' or not c['id']:raise ValueError('wrong tool')
                record['call']=dict(id=c['id'],delta_m=proposal(json.loads(c['function']['arguments'])))
        except Exception as exc:
            record['error']='invalid_proposal:'+type(exc).__name__
    record['ready_ns']=monotonic_ns()
    put(folder/f'{turn}.proposal.json',record)
    return record


class Signal(Timed):
    second=None
    job=None

    def sample(self):
        change=self.second is None and self.d.time>=1.2-1e-9
        if change:
            # Only rendering material changes. No geometry, pose, collision or permission change.
            if self.condition=='signal':self.m.geom('block0').rgba[:3]=[.89,.045,.025]
            if self.condition=='incidental':self.m.geom('block1').rgba[:3]=[.9,.7,.04]
            emit(self,'intervention',condition=self.condition)
        super().sample()
        if change:
            self.second=deepcopy(self.stream.log[-2:])
            emit(self,'second_available',evidence=[r['evidence'] for r in self.second])
            if self.mode=='live':self.submit()

    def submit(self):
        if self.job is not None or not self.second:raise ValueError('bad proposal lifecycle')
        self.job=self.pool.submit(decide,self.run,self.second,2,self.prior)


def trial(tag):
    change,mode=CASES[tag]
    home=Path(os.environ['R04_OUTPUT'])
    link=home/(tag+'.json')
    with link.open('x') as f:
        json.dump(dict(tag=tag,condition=change,mode=mode,code=subprocess.check_output(
            ['git','rev-parse','HEAD'],text=True).strip(),start_ns=monotonic_ns()),f)
    s,e=create(Signal)
    print(tag,change,mode,flush=True)
    s.condition,s.mode=change,mode
    emit(s,'case',tag=tag,condition=change,mode=mode)
    (home/(tag+'.run')).write_text(s.run.name)
    try:
        c=Carry(s,e)
        preview=c.prepare()
        p=decide(s.run,deepcopy(s.stream.log[-2:]),1,None)
        emit(s,'pending_only',packet=p)
        if p['error']:raise RuntimeError(p['error'])
        s.prior=None if p['call'] is None else ['shift_world',dict(delta_m=p['call']['delta_m'])]
        with ThreadPoolExecutor(max_workers=1) as s.pool:
            c.pick(preview)
            emit(s,'pick_boundary')
            if mode!='live':s.submit()
            if mode!='paused':
                while not s.job.done():s.step(1)
            packet=s.job.result()
        emit(s,'consume',packet=packet)
        if packet['error']:raise RuntimeError(packet['error'])
        choice=packet['call']
        if choice:
            if p['call'] and choice['id']==p['call']['id']:raise ValueError('duplicate call')
            c.shift(choice['id'],dict(delta_m=choice['delta_m']))
        c.finish()
        if s.locked:raise RuntimeError('guard')
        print(tag,s.prior,choice,round(s.d.time,4),flush=True)
    finally:
        s.close()


if __name__=='__main__':
    for name in sys.argv[1:]:trial(name)

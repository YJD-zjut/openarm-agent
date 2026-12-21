"""OpenArm adapter for the Scientist's shift_world(delta_m) proposal in 53c5eeb.
This controlled transfer probe is separate from the unrestricted agent interface.
The original single writer performs every motion and maintains contact permissions.
"""
import json
import math
from time import monotonic_ns
from pathlib import Path

import numpy as np
from jsonschema import validate

from backend import fk, put
from plan import PADS
from timing04 import follow
from rua_r04.live import Active, Live

CAPABILITY='openarm_v1_sim/shift_world/v1'
SHIFT=dict(type='object',required=['delta_m'],additionalProperties=False,
           properties=dict(delta_m=dict(type='array',items=dict(type='number'),minItems=3,maxItems=3)))


def proposal(args):
    validate(args,SHIFT)
    if not all(type(x) in (int,float) and math.isfinite(x) for x in args['delta_m']):
        raise ValueError('nonfinite or invalid shift')
    return [float(x) for x in args['delta_m']]


def emit(s,kind,**data):
    event=dict(run=s.run.name,body='openarm_v1_sim',kind=kind,sim_s=s.d.time,
               ns=monotonic_ns(),sequence=len(s.ops),**data)
    with (s.run/'activity.jsonl').open('a') as f:
        print(json.dumps(event,allow_nan=False),file=f)


class Timed(Live):
    """First control transition and first actual joint change per operation."""
    recording=False

    def _integrate(self):
        if not self.recording:
            return super()._integrate()
        active=self.ops and self.ops[-1]['status']=='started'
        if not active or getattr(self,'changed',None)==len(self.ops):
            return super()._integrate()
        attempt=self.ops[-1]['attempt_id']
        q=self.d.qpos[9:18].copy()
        if getattr(self,'started_seq',None)!=len(self.ops):
            self.started_seq=len(self.ops)
            emit(self,'control_before_integration',attempt=attempt,q=q.tolist(),ctrl=self.d.ctrl[8:].tolist())
        super()._integrate()
        dq=self.d.qpos[9:18]-q
        if np.any(dq):
            self.changed=len(self.ops)
            emit(self,'encoder_change',attempt=attempt,dq=dq.tolist(),
                 limitation='includes drift; not proof of intended effect')


class Carry:
    """A confirmed prefix followed by a separately authorised, once-only relative move."""
    def __init__(self,s,e):
        self.s=s
        self.e=e
        self.ev=dict(observations=[],calls=[],search=[])
        self.writes=set()
        self.pending=None
        self.schema={t['function']['name']:t['function']['parameters'] for t in e.setup()[1]}

    def call(self,name,**args):
        s=self.s
        validate(args,self.schema[name])
        emit(s,'invoke',name=name,args=args)
        result=self.e.call(s,name,args,self.ev)
        self.ev['calls'].append(dict(tool=name,args=args,result=result))
        put(s.run/'developer.json',self.ev)
        emit(s,'return',name=name,attempt=result.get('attempt_id'),status=result.get('status'),
             error=result.get('error',result.get('reason')),locked=s.locked)
        if s.locked or (name in self.e.writes and result.get('status')!='completed'):
            raise RuntimeError('no confirmed continuation')
        return result

    def prepare(self):
        # Same E03 setup and preview request as A02, no learned or target truth input.
        s=self.s
        self.call('get_robot_snapshot')
        pixel=[int(x) for x in s.views['d415'][1]['uv']]
        self.call('watch_pixel',snapshot_id=s.snap,camera='d415',pixel=pixel,views=['d415','d435'])
        opts=self.call('prepare_grasp_preview',snapshot_id=s.snap,view='d415',index=1,
                       destination=[.3334816406688492,-.13886446332628805])['options']
        opt,=opts
        return opt['preview_id']

    def pick(self,preview):
        r=self.call('execute_grasp_attempt',preview_id=preview,after_operation=0)
        self.pending=r['attempt_id']

    def shift(self,call_id,args):
        s=self.s
        d=proposal(args)
        if (not isinstance(call_id,str) or not call_id or call_id in self.writes or not self.pending or
            s.locked or len(s.ops)!=1 or s.ops[-1].get('attempt_id')!=self.pending or
            s.ops[-1]['status']!='completed' or not s.planner.payload or not PADS<=s.touch()
            or 'front_table' in s.touch()):
            raise ValueError('transfer precondition unresolved')
        # 'base' translation in backend.target is expressed directly in MJCF world axes.
        # No frame relation is assumed for other robots or hardware.
        native=dict(action='move_relative',frame='base',after_operation=len(s.ops),
                    translation_m=d,rotation_vector_rad=[0.,0.,0.],
                    assessment=dict(holding_state='candidate',
                                    reason='verified carry interlock active; actual stability unknown'))
        self.writes.add(call_id)
        pred=self.pending
        self.pending=None
        emit(s,'resolve',capability=CAPABILITY,intent='shift_world',command=call_id,
             predecessor=pred,delta_m=d,start_tcp=fk(s.d).tolist(),native=native)
        r=self.call('execute_robot_action',**native)
        emit(s,'receipt',command=call_id,attempt=r['attempt_id'],measured=r['actual_base'],
             intent_error=r['error'],status=r['status'])
        return r

    def finish(self):
        s=self.s
        if s.stream is not None:
            put(s.run/'watch.json',s.stream.read(s.d.time))
            s.stream=None
        emit(s,'before_follow',locked=s.locked)
        follow(s)
        emit(s,'after_follow',locked=s.locked)


def create(body=Timed):
    e=Active('E03','hold')
    cfg=e.setup()[0]
    s=body(cfg)
    print('run',s.run.name,flush=True)
    s.recording=True
    return s,e


def witness():
    s,e=create()
    try:
        c=Carry(s,e)
        preview=c.prepare()
        c.pick(preview)
        spec=dict(delta_m=[.03,0.,0.])
        print('shift',c.shift('fixture-1',spec)['actual_base'])
        for key in ('fixture-1','unrelated'):
            try:c.shift(key,spec)
            except ValueError:continue
            raise AssertionError('reused transfer')
        assert len(s.ops)==2
        c.finish()
        print('locked',s.locked,'end',s.d.time)
    finally:s.close()


if __name__=='__main__':witness()

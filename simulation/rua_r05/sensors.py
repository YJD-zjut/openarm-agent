"""Historical sensor access without creating an action snapshot."""
from pathlib import Path
import numpy as np
from r01_short import tool
from r02_live import message
from r04_event import read_live
from rua_r05.workspace import Session


class SensorSession(Session):
    @property
    def model_tools(self):
        tools=super().model_tools
        if self.diagnostic:
            return tools
        return tools + [tool('sensor_history',
            'Read motion-time dual RGB-D history. Omit step for the available index; request a published step to see the actual dual images. Historical data does not create a current action snapshot or authorize motion.',
            dict(step=dict(type='integer',minimum=1)),[])]

    def actor(self,cid,name,a):
        if name!='sensor_history' or self.diagnostic:
            return super().actor(cid,name,a)
        if not cid or cid in self.seen:
            raise ValueError('duplicate call')
        self.seen.add(cid)
        self.event('sensor_request',call_id=cid,args=a,source=self.source)
        try:
            if not isinstance(a,dict) or set(a)-{'step'}:
                raise ValueError('unexpected argument')
            if not a:
                steps=sorted(int(p.stem.removeprefix('r05-frame-'))
                             for p in self.arm.run.glob('r05-frame-*.npz'))
                r=dict(status='read',steps=steps,scope='historical captures')
            else:
                step=a['step']
                if type(step) is not int or step<1:
                    raise ValueError('positive step required')
                p=self.arm.run/f'r05-frame-{step}.npz'
                src=read_live(p,self.arm.run.name)
                if src['step']!=step:
                    raise ValueError('capture identity mismatch')
                with np.load(p,allow_pickle=False) as x:
                    image=message(x)
                image['content'][0]['text']='Historical only. Sensor capture; no action snapshot. '+image['content'][0]['text']
                self.extra=image
                r=dict(status='read',source=src,action_snapshot=False)
        except (OSError,ValueError,TypeError) as e:
            r=dict(status='not_started',reason=str(e),dispatched=False)
        self.event('sensor_result',call_id=cid,result=r)
        return r

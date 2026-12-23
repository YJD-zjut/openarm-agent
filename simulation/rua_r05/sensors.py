"""Historical sensor access without creating an action snapshot."""
from pathlib import Path
import numpy as np
from r01_short import tool
from r02_live import message
from r04_event import read_live
from rua_r05.workspace import Session


class SensorSession(Session):
    def parse_calls(self, choice, snapshot, *, spatial):
        parsed = super().parse_calls(choice, snapshot, spatial=spatial)
        if not (len(parsed) > 1 and all(name == 'invalid_batch' and
                args.get('error') == 'unsafe concurrent actions'
                for _, name, args in parsed)):
            return parsed
        names = {c['function']['name'] for c in choice['message']['tool_calls']}
        if 'sensor_history' not in names or names - {'sensor_history', 'last_receipt', 'past_view'}:
            return parsed
        # These are archive reads, including during isolation. No current
        # snapshot, frame acquisition, state reconciliation or motion needed.
        from r03c import protocol
        return protocol(choice, snapshot, spatial=spatial, additional_reads=('sensor_history',))

    @property
    def model_tools(self):
        tools=super().model_tools
        return tools + [tool('sensor_history',
            'Read motion-time dual RGB-D history, including after an isolated execution. Omit step for the available index; request a published step to see the actual dual images. Historical data does not create a current action snapshot, reconcile an unknown execution or authorize motion.',
            dict(step=dict(type='integer',minimum=1)),[])]

    def actor(self,cid,name,a):
        if name!='sensor_history':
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

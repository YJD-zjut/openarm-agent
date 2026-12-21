"""Autonomous simulation. Developer changes only a visible material during simulation time."""
import hashlib
import json
import sys

from backend import put
from rua_e.tasks import task
from rua_g2.service import Native
from rua_r04.history import History
from rua_r04.live import Live
from study import run


class Fixture(Live):
    signal=False
    def _integrate(self):
        # Native v1 simulation step, regardless of observation, subscription, or policy.
        present=1.5-1e-9<=self.d.time<4.-1e-9
        if present!=getattr(self,'interval',False):
            self.interval=present
            color=self.m.geom('block1').rgba
            before=color.copy()
            if present:
                self.initial=before
                if self.signal:
                    color[:3]=[.89,.045,.025]
            else:
                color[:]=self.initial
            with (self.run/'fixture.jsonl').open('a') as log:
                print(json.dumps(dict(t=self.d.time,before=before.tolist(),after=color.tolist())),file=log)
        super()._integrate()


class Change(Fixture):
    signal=True


class Process(History):
    def __init__(self,change):
        super().__init__('E05','place')
        self.sim_class=Change if change else Fixture

    def setup(self):
        cfg,tools,prompt,budget=super().setup()
        prompt+=(' 同时，请判断运动期间旁边小方块的颜色有没有短暂变化，给出可支持判断的观察时刻和颜色。'
                 '证据不足的部分请说明，未采到变化不能证明从未变化。')
        self.digest=hashlib.sha256(json.dumps([cfg,task(self.key,self.goal)[2],prompt],sort_keys=True).encode()).hexdigest()
        return cfg,tools,prompt,budget

    def begin(self,s,h,e):
        hist=super().begin(s,h,e)
        put(s.run/'intervention.json',dict(active=s.signal,object='block1',interval_s=[1.5,4.],
                                           source='render color only; offline evaluation'))
        return hist


if __name__=='__main__':
    tag,arm=sys.argv[1:]
    if arm not in ('change','constant'):
        raise ValueError(arm)
    print(run(tag,model=Native(32768),experiment=Process(arm=='change'),limit=None))

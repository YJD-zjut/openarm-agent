"""Independent full-policy trials, natural-language goals and a declared optical event."""
import hashlib
import json
import sys

from backend import put
from rua_e.tasks import task
from rua_g2.service import Native
from rua_r04.history import History
from rua_r04.live import Live
from study import run


class Event(Live):
    def _integrate(self):
        active=1.5-1e-9<=self.d.time<4.-1e-9
        if active!=getattr(self,'event_active',False):
            self.event_active=active
            rgba=self.m.geom(self.optical_geom).rgba
            before=rgba.copy()
            if active:
                self.initial_rgba=before
                if self.optical_change:rgba[:3]=[.89,.045,.025]
            else:rgba[:]=self.initial_rgba
            with (self.run/'fixture.jsonl').open('a') as f:
                print(json.dumps(dict(t=self.d.time,before=before.tolist(),after=rgba.tolist())),file=f)
        super()._integrate()


class Trial(History):
    sim_class=Event
    def __init__(self,key,goal,change):
        super().__init__(key,goal)
        self.change=change

    def setup(self):
        cfg,tools,prompt,budget=super().setup()
        label={'E03':'绿色圆柱','E05':'蓝色方块'}[self.key]
        prompt+=(' 同时，请判断旁边'+label+'在操作期间有没有短暂变色。'
                 '报告实际观测时段与证据，未观察的部分保留未知。')
        self.digest=hashlib.sha256(json.dumps([cfg,task(self.key,self.goal)[2],prompt],sort_keys=True).encode()).hexdigest()
        return cfg,tools,prompt,budget

    def started(self,s):
        # Controlled optical event only. No action, point selection or evaluation in policy.
        idx=task(self.key,self.goal)[2]
        s.optical_geom='block'+str(1-idx)
        s.optical_change=self.change
        put(s.run/'intervention.json',dict(active=self.change,geom=s.optical_geom,interval_s=[1.5,4.],
                                           source='render material, offline only'))

if __name__=='__main__':
    tag,key,goal,arm,port,*modes=sys.argv[1:]
    thinking=bool(modes and modes==['thinking'])
    if modes and modes!=['thinking']:raise ValueError(modes)
    if arm not in ('change','constant'):raise ValueError(arm)
    print(run(tag,model=Native(262144,port=int(port),thinking=thinking,timeout=1800),effort='high' if thinking else 'low',experiment=Trial(key,goal,arm=='change'),limit=None))

"""Developer controls only. Reuse V02 motion and isolated ground-truth pass."""
import json
import sys
from rua_r04.paired import Paired
from rua_r04.witness import developer
from rua_r04a.region_history import RegionHistory


class Optical(Paired):
    def _integrate(self):
        active=1.5-1e-9<=self.d.time<4.-1e-9
        if active!=getattr(self,'interval',False):
            self.interval=active
            index=0 if self.condition=='other' else 1
            rgba=self.m.geom(f'block{index}').rgba
            if active:
                self.old=rgba.copy()
                if self.condition=='same_color':
                    rgba[:]=self.m.geom('block0').rgba
                elif self.condition!='constant':
                    rgba[:3]=[.89,.045,.025]
            else:
                rgba[:]=self.old
            with (self.run/'fixture.jsonl').open('a') as f:
                print(json.dumps(dict(condition=self.condition,index=index,active=active,
                                      time_s=self.d.time,rgba=rgba.tolist())),file=f)
        super()._integrate()


if __name__=='__main__':
    mode=sys.argv[1]
    if mode not in ('change','constant','other','same_color'):
        raise ValueError(mode)
    class Controlled(RegionHistory):
        sim_class=type('Case',(Optical,),dict(condition=mode))
    developer(Controlled)

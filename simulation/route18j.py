"""Simulation only. Optional height margin on loaded transit, no change to release."""
from contact18i import Test,Contact,run
from rounds18i import cases
import numpy as np
class Raised(Contact):
    margin=.04
    def path(self,key):
        x,q,up,via=super().path(key)
        up=up+[0,0,self.margin]
        end=x+up
        start=self.data['eef']
        via=[v+[0,0,self.margin] for v in via]
        self.guard(via+[end,x,end])
        return x,q,up,via
class Higher(Test):
    sim_class=Raised

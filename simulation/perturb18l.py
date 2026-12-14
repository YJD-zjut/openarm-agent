"""Controlled command offsets. Replays baseline pre-place sequence, retains guards."""
from offset18k import *
import sys,traceback
conditions={'LA':[-.105,0,0],'LB':[0,-.105,0],'LC':[0,.105,0],'LD':[0,-.065,0],'LE':[-.065,0,0]}
class Probe(Raised):
    def path(self,key):
        x,q,up,via=super().path(key)
        x=x+self.delta
        self.guard(via+[x+up,x,x+up])
        return x,q,up,via
if __name__=='__main__':
    Offset.sim_class=Probe
    base.Higher=Offset
    for k in sys.argv[1:]:
        for name,Probe.delta in conditions.items():
            print('START',k,name,flush=True)
            try:base.replay(name,k)
            except Exception:traceback.print_exc()

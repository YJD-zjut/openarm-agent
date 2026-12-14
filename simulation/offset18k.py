"""Controlled simulated placement error, never changes a simulated object."""
import replay18j as base
from route18j import Higher,Raised
class Bias(Raised):
    def path(self,key):
        x,q,up,via=super().path(key)
        x=x+[-.145,0,0]
        self.guard(via+[x+up,x,x+up])
        return x,q,up,via
class Offset(Higher):
    sim_class=Bias
if __name__=='__main__':
    base.Higher=Offset
    for k in ['J','J3','J4','J5']:base.replay('KO',k)

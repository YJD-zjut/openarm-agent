"""Post-hoc engineering regression, no learned or task-specific policy."""
from loop18e import *
class Segment(Auto):
    def path(self,key):
        x,q,up,via=super().path(key)
        start=self.data['eef']
        if not via and (x+up)[2]>=start[2] and np.linalg.norm(x+up-start)>.30:
            via=[(start+x+up)/2]
            self.guard(via+[x+up,x,x+up])
        return x,q,up,via
if __name__=='__main__':
    Table.sim_class=Segment
    for i in [1,2]:trial('S',i)

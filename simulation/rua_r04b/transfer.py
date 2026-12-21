"""Developer comparison only. Reconcile measured tabletop height with the actual insertion."""
import sys
from rua_r04b.center import CenterBody,Alternate,test

class Transfer(CenterBody):
    def place(self,**goal):
        self.lower_tcp_above_table=self.grasp_height-self.insertion-self.preload
        print('measured_height/insertion/preload/low',self.grasp_height,self.insertion,
              self.preload,self.lower_tcp_above_table)
        return super().place(**goal)

if __name__=='__main__':
    Transfer.preload={'neutral':0.,'legacy':.00055}[sys.argv[1]]
    Alternate.sim_class=Transfer
    test('RB01',True)

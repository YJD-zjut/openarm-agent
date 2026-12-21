"""Developer contrast only. Align nominal finger pad centre to assumed tabletop box midheight."""
from rua_r04b.optical_test import Standard,Alternate,test
from rua_r04b.visibility import ViewBody
from rua_g2.body import OFFSET
import sys

class CenterBody(ViewBody):
    def prepare_grasp_preview(self,*a,**kw):
        h=kw['item']['height']
        self.insertion=h/2-OFFSET[2]
        print('tabletop_assumption',h,'insertion',self.insertion)
        return super().prepare_grasp_preview(*a,**kw)

if __name__=='__main__':
    # Each isolated developer run creates one preview for one patch only.
    Standard.sim_class=Alternate.sim_class=CenterBody
    test(sys.argv[1],True)

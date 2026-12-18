"""Opt-in simulation. A contact-terminated descent has no reusable position goal."""
import copy
from r03d_place import Place

class LandingAware(Place):
    @property
    def model_tools(self):
        tools=copy.deepcopy(super().model_tools)
        for t in tools:
            f=t['function']
            if f['name']=='maintain_pose':
                f['description']+=' After lower_until_support, last_target is unavailable until a new move. current_state holds the measured dispatch pose, with possible drift.'
        return tools

    def actor(self,cid,name,args):
        r=super().actor(cid,name,args)
        if name=='lower_until_support' and r.get('status')!='not_started':
            self.last_motion=None
            self.event('hold_reference_invalidated',call_id=cid,status=r.get('status'))
        return r

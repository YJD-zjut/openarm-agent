"""Explain a rejection, without changing planning, execution or motion permissions."""
from limits13 import bounds
from r03f_continue import Defined

def explain(name,args,state,result):
    if (name not in ('move','preview_move') or result.get('status')!='not_started'
        or result.get('reason')!='outside_body_or_support_clearance'
        or not isinstance(args,dict) or args.get('frame')!='world'
        or state.get('status')!='confirmed' or state.get('locked') is not False):
        return result
    lo,hi=bounds(state['base_z'],state['surface'],upper=state.get('workspace_upper_z'))
    z=args['xyz_m'][2]
    if lo<=z<=hi:return result
    return dict(result,clearance_check=dict(state_id=state['id'],
        interpretation='world xyz_m is an absolute TCP target, not a displacement',
        requested_world_z_m=z,allowed_world_z_m=[lo,hi],
        scope='height preflight only; no reachability or collision guarantee'))

class ClearanceFeedback:
    context_call=None
    def actor(self,cid,name,a):
        outer=self.context_call
        self.context_call=(cid,name,a)
        try:return super().actor(cid,name,a)
        finally:self.context_call=outer

    def feedback(self,cid,result):
        ctx=self.context_call
        if ctx and cid==ctx[0] and result.get('reason')=='outside_body_or_support_clearance':
            result=explain(ctx[1],ctx[2],self.current(),result)
        return super().feedback(cid,result)


class Explained(ClearanceFeedback,Defined):
    """Original R03-F diagnostic still has its original policy."""
    pass

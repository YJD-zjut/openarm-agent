"""Developer matched control, no policy input, only simulation."""
import sys
from backend import put
from rua_r04b.trial import Temporal, Direct
from rua_r04b.visibility import ViewChoice

class Standard(ViewChoice,Direct):pass
class Alternate(ViewChoice,Temporal):pass

def test(layout,fit):
    exp=Standard('ordinary') if layout=='E02' else Alternate('constant')
    cfg,api,_,_=exp.setup()
    assert cfg['case'].split('-')[0]==layout
    s=exp.sim_class(cfg)
    exp.started(s)
    print(layout,s.run.name,fit)
    ev=dict(calls=[],observations=[],search=[])
    def call(n,**args):
        exp.validate_arguments(s,n,args,exp.tools_for(s,api))
        r=exp.call(s,n,args,ev)
        ev['calls'].append(dict(tool=n,args=args,result=r))
        print(n,r.get('status'),r.get('reason'),r.get('error'))
        return r
    try:
        sid=call('get_robot_snapshot')['snapshot_id']
        # Same operator selection from the visible colour for each pair.
        idx=max(range(len(s.views['d415'])),key=lambda i:s.views['d415'][i]['rgb'][0])
        plans=call('prepare_grasp_preview',snapshot_id=sid,view='d415',index=idx,fit_wrist=fit)
        plan=plans['options'][0]
        print(plan)
        r=call('execute_grasp_attempt',preview_id=plan['preview_id'],after_operation=0)
        if s.ops and 'alignment' in s.ops[-1]:
            snap=s.ops[-1]['alignment']['snapshot_id']
            print('wrist',[(x['edge'],x['span']) for x in s.surfaces[snap]['d435']])
        if layout=='RB01' and not s.locked and r.get('status')=='completed':
            sid=call('get_robot_snapshot')['snapshot_id']
            call('place_on_support',snapshot_id=sid,x_m=cfg['zone'][0],y_m=cfg['zone'][1],after_operation=1)
    finally:
        put(s.run/'developer.json',ev)
        s.close()
if __name__=='__main__':test(sys.argv[1],bool(int(sys.argv[2])))

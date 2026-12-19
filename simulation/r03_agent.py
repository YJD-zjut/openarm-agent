"""Opt-in Workspace on the existing single-writer Panda session."""
import sys,time,json,copy
from r02e import Spatial,Body,TASK,trial,pins,evaluate,tool
from r03_plan import predict

class Workspace(Spatial):
    @property
    def model_tools(self):
        out=super().model_tools
        if self.variant=='base':return out
        move=next(t['function']['parameters'] for t in out if t['function']['name']=='move')
        out+= [tool('preview_move','Save a proposed move. Predict sampled IK and visible point overlap with current, swept and final hand geometry; use current image only. Does not move. Revise by proposing another.',move['properties'],move['required']),
               tool('inspect_plan','Read a saved proposal; historical after movement.',{'ref':dict(type='string')},['ref']),
               tool('execute_plan','Submit an unchanged fresh preview goal to normal OSC move. Predicted joint path is NOT enforced. All protections apply.',{'ref':dict(type='string')},['ref'])]
        if self.variant=='memory':
            out.append(tool('prior_effect','Optional historical observations on approaching and closing; conditions may differ. No target or action supplied.',{},[]))
        return out

    def actor(self,cid,name,a):
        if name not in ('preview_move','execute_plan','inspect_plan','prior_effect'):
            return super().actor(cid,name,a)
        if self.unknown or not cid or cid in self.seen or self.log.inflight:raise RuntimeError('unconfirmed or duplicate')
        state=self.current()
        self.event('workspace_request',call_id=cid,tool=name,args=a,state_id=state['id'])
        try:
            if name=='preview_move':
                if not self.snapshot or self.snapshot['state_id']!=state['id'] or 'agentview_z' not in self.arm.data:raise ValueError('observe for current depth')
                _,cmd,_=self.prepare_motion('move',a,state)
                if state['locked']:raise ValueError('locked')
                pred=getattr(self,"predict_path",predict)(self.arm.run/'actual.xml',self.arm.data,self.arm.data['arm_q'],cmd)
                joints=pred.pop('joints')
                key='p'+str(len(self.plans)+1)
                rec=dict(ref=key,state=state['id'],snapshot=self.snapshot['snapshot_id'],args=copy.deepcopy(a),prediction=pred)
                self.event('workspace_plan',record=rec,joints=joints)
                self.plans[key]=rec
                if hasattr(self,"bind_plan"):self.bind_plan(key,state)
                result=dict(status='read',**rec)
            elif name=='prior_effect':
                if self.variant!='memory' or a:raise ValueError('unavailable')
                result=dict(status='read',source='self-reviewed E base4102 and read4102, same Panda, exploratory only',
                    evidence='A short hold followed opposed contact in one episode. In another episode descent finished, then the palm contacted during closure. The measured open-hand clearance at arrival cannot establish clearance during closure. Object placement, approach and tracking can differ. No reusable pose established.')
            else:
                if set(a)!={'ref'} or not isinstance(a['ref'],str) or a['ref'] not in self.plans:raise ValueError('unknown reference')
                rec=self.plans[a['ref']]
                fresh=self.snapshot is not None and rec['state']==state['id'] and rec['snapshot']==self.snapshot['snapshot_id'] and not state['locked']
                if hasattr(self,'check_binding'):fresh=self.check_binding(rec,state,fresh)
                if name=='execute_plan':
                    if not fresh:raise ValueError('stale or locked')
                    _,cmd,_=self.prepare_motion('move',rec['args'],state)
                    if cmd!=rec['prediction']['target']:raise ValueError('changed target')
                result=dict(status='read',fresh=fresh,**rec)
        except ValueError as e:result=dict(status='not_started',reason=str(e))
        if name=='execute_plan' and result['status']=='read':
            if getattr(self,'g2',False):
                self.event('goal_resolution',cid=cid,ref=a['ref'],resolved=cmd,mode='OSC goal only')
            return super().actor(cid,'move',rec['args'])
        self.seen.add(cid)
        self.log.decide(self.log.obs,self.source,dict(name=name,args=a,call_id=cid,state_id=state['id']))
        return self.feedback(cid,result)

def run(i,variant):
    pins()
    b=Body(dict(fixture14=i,initial=0,r02_hand=True,r03=True))
    try:
        s=Workspace(b,'S5')
        s.variant=variant
        s.plans={}
        try:
            s.event('r03',variant=variant)
            trial(s,TASK['K1'],time.monotonic()+900)
            evaluate(s,'K1',time.monotonic()+120)
        finally:s.close()
    finally:b.close()
if __name__=='__main__':run(int(sys.argv[1]),sys.argv[2])

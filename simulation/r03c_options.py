"""C22 opt-in read-only alternatives; no motion, no automatic selection."""
from r03c_localize import Localized,Body,pins,autonomous
from r03b import tool
from r03c_route import routes

def options(xml,data,cmd):
    return [dict(via=r['via'],peak=r['peak'],complete=bool(r['end']),seconds=r['seconds'])
            for r in routes(xml,data,cmd) if r['via'] is not None]

class Options(Localized):
    @property
    def model_tools(self):
        tools=super().model_tools
        if not self.diagnostic:
            tools.append(tool('route_options','Compare single bends for a fresh preview ref. Read only. Via is an intermediate world position in metres at goal orientation, not executed. execute_plan still moves directly. Use ordinary moves for any chosen waypoints. Reassess after motion.',dict(ref=dict(type='string')),['ref']))
        return tools
    def actor(self,cid,name,a):
        if name!='route_options' or self.diagnostic:return super().actor(cid,name,a)
        if not cid or cid in self.seen or self.unknown or self.log.inflight:raise RuntimeError('unconfirmed')
        self.seen.add(cid)
        state=self.current()
        self.log.decide(self.log.obs,self.source,dict(call_id=cid,name=name,args=a,state_id=state['id']))
        try:
            if type(a)!=dict or set(a)!={'ref'} or type(a['ref'])!=str or a['ref'] not in self.plans:
                raise ValueError('invalid reference')
            rec=self.plans[a['ref']]
            if not self.check_binding(rec,state,bool(self.snapshot and rec['snapshot']==self.snapshot['snapshot_id'])):raise ValueError('stale or relative plan')
            cmd=rec['prediction']['target']
            if self.prepare_motion('move',rec['args'],state)[1]!=cmd:raise ValueError('changed target')
            out=dict(status='read',ref=a['ref'],state=state['id'],target=cmd,
                limits='IK and sampled depth overlap. Hidden space and actual OSC path unknown. Zero counts do not certify clearance.',
                alternatives=options(self.arm.run/'actual.xml',self.arm.data,cmd))
        except ValueError as e:out=dict(status='not_started',reason=str(e))
        return self.feedback(cid,out)
if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=3502,initial=0,r02_hand=True,r03=True,r02_family='root6'))
    try:
        s=Options(b,'conditional')
        try:autonomous(s)
        finally:s.close()
    finally:b.close()

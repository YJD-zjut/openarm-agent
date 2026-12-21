"""Single-writer R01 simulation session. No evaluation or physical truth imports."""
from harness01.ledger import Episode
from r01_api import resolve, grip_command
import time, hashlib, json, uuid

CAMS=('agentview','robot0_eye_in_hand')
def digest(x):
    return hashlib.sha256(x).hexdigest()

class Session:
    def __init__(self,arm,policy,source,limit=230):
        self.arm=arm
        self.log=Episode(arm.run,body='Panda.sim',policy=policy,capability='R01')
        self.source=source
        self.limit=limit
        self.seen=set()
        self.snapshot=None
        self.readonly=False
        self.unknown=False
        self.window46=getattr(arm,'window46',False)
        if self.window46:
            from r01_d046 import init_prefix
            self.log.window46=True
            self.prefix46=init_prefix(arm.run)
        self.capture()

    def event(self,kind,**data):
        return self.log.emit(kind,wall_ns=time.monotonic_ns(),**data)

    def current(self):
        d=self.arm.data
        return dict(id=self.log.id+str(self.log.op),eef=d['eef'].tolist(),
                    quat=d['quat'].tolist(),surface=float(d['surface']),base_z=float(d['base_z']),
                    gap_m=float(self.arm.gap()),steps=int(d['steps']),time=float(d['time']),
                    locked=self.log.locked or self.arm.locked or self.readonly,
                    status='unknown' if self.unknown else 'confirmed',
                    **({'workspace_upper_z':float(d['workspace_upper_z'])} if 'workspace_upper_z' in d else {}))

    def capture(self):
        if self.unknown:raise RuntimeError('unknown execution')
        self.arm.frame(None)
        d=self.arm.data
        sn=uuid.uuid4().hex
        s=self.current()
        self.snapshot=dict(snapshot_id=sn,state_id=s['id'],eef=s['eef'],quat=s['quat'])
        fields={c+suffix:d[c+suffix] for c in CAMS for suffix in ('','_z','_T','_K')}
        self.log.observe(sn,list(CAMS),s['steps'])
        self.event('sample',state=s,snapshot_id=sn,obs=self.log.obs,
                   source_index=self.arm.i-1,hashes={k:digest(v.tobytes()) for k,v in fields.items()})
        return dict(snapshot_id=sn,body=s)

    def feedback(self,call_id,result):
        self.event('receipt',call_id=call_id,result=result)
        return result

    def prepare_motion(self,name,args,state):
        if name=='move':
            target=resolve(args,state,self.snapshot)
            cmd=dict(xyz=target['xyz'],quat=target['quat'])
            reserve=54
        elif name=='gripper' and type(args) is dict and set(args)=={'command'}:
            cmd=dict(grip=grip_command(args['command']))
            target=cmd
            reserve=12
        elif name=='_evaluation' and getattr(self,'_extending',False):
            cmd=target={'maintain':5}
            reserve=5
        else:raise ValueError('unsupported')
        return target,cmd,reserve

    def call(self,call_id,name,args,state_id):
        if not call_id or call_id in self.seen:
            return self.feedback(call_id,dict(status='not_started',reason='duplicate_or_missing_id'))
        self.seen.add(call_id)
        if self.unknown:
            return self.feedback(call_id,dict(status='unknown',reason='reconcile_before_retry'))
        s=self.current()
        raw=dict(name=name,args=args,call_id=call_id,state_id=state_id)
        decision=self.log.decide(self.log.obs,self.source,raw)
        self.event('decision_time',decision=decision)
        if name in ('observe','read_body_state') and args=={}:
            result=self.capture() if name=='observe' else dict(body=s)
            self.event('read',decision=decision,obs=self.log.obs)
            return self.feedback(call_id,dict(status='read',**result))
        try:
            if state_id!=s['id']:raise ValueError('stale_state')
            if s['locked']:raise ValueError('locked')
            target,cmd,reserve=self.prepare_motion(name,args,s)
            if hasattr(self,'a11_check'):self.a11_check(cmd,reserve)
            if self.limit is None:
                from r03re_window import check_worker
                check_worker(self.arm)
            elif s['steps']+reserve>self.limit:raise ValueError('insufficient_segment_budget')
        except (ValueError,OverflowError,TypeError) as e:
            self.event('refused',decision=decision,reason=str(e))
            return self.feedback(call_id,dict(status='not_started',reason=str(e)))
        self.event('authorized',decision=decision,before=s,target=target)
        ex=self.log.begin(decision,self.log.op)
        self.event('dispatch',execution=ex,cmd=cmd)
        binding = {}
        outcome='ordinary'
        watch=None
        try:
            if getattr(self.arm,'isolated_r01',False):
                binding=dict(execution=ex,revision=self.arm.audit_revision)
                if self.window46:
                    from r01_d046 import check_prefix,verify
                    check_prefix(self.arm.run,self.prefix46)
                proof=self.arm.dispatch_checked(ex,cmd,s['steps'])
                from r01_ack import confirm
                try:
                    confirm(self.arm.run,binding,cmd,s['steps'],self.arm.data,proof,window=self.window46)
                    if self.window46:outcome=verify(self.arm.run,self.prefix46,self.arm.data,proof)
                    if 'watch_pixel' in cmd:
                        from r04b_watchdog import receipt
                        watch=receipt(self.arm.run,ex,s['steps'],int(self.arm.data['steps']))
                    if 'maintain' in cmd and not self.arm.data['error'] and proof['steps']!=5:
                        raise RuntimeError('short evaluation')
                except Exception as exc:
                    self.event('unverified_ack',execution=ex,received_digest=digest(repr(proof).encode()),
                               verification_error=dict(type=type(exc).__name__,message=str(exc)),
                               reported_status=proof.get('status') if isinstance(proof,dict) else None,
                               reported_first=proof.get('first') if isinstance(proof,dict) else None)
                    raise
                self.event('boundary',execution=ex,proof=proof)
                if proof['status']=='unknown':raise RuntimeError('uncertain coverage')
            else:
                self.arm.frame(cmd)
            n=int(self.arm.data['steps'])
            if not 0<=n-s['steps']<=reserve:raise RuntimeError('invalid step count')
            error=str(self.arm.data['error'])
        except Exception as exc:
            self.unknown=True
            result=dict(status='unknown',reason=type(exc).__name__,**binding)
            self.log.finish(ex,result)
            return self.feedback(call_id,result)
        status='interrupted' if error else 'motion_completed'
        if outcome!='ordinary':
            status='partial'
            self.readonly=outcome=='read_only'
        result=dict(**binding,status=status,reason=error,steps=n,operation_number=self.log.op+1,
                    stage='partial' if error and n>s['steps'] else 'no_step' if n==s['steps'] else 'complete')
        if watch is not None:
            result['monitor']=watch
            if watch['brake'] and not error:
                result.update(status='partial',stage='partial',reason='visual_revocation')
        if self.window46 and name=='move':
            from r01_d046 import residual
            result.update(residual(cmd,self.arm.data),resolved=cmd,actual_steps=n-s['steps'],
                permission=outcome,prior_snapshot='historical',measured_time=float(self.arm.data['time']))
        self.event('effect',execution=ex,sim_time=float(self.arm.data['time']),result=result)
        self.log.finish(ex,result)
        self.arm.ops=self.log.op
        self.snapshot=None
        # Internal measured sample for the next decision. Not an image delivered to the model.
        self.log.observe(uuid.uuid4().hex,['proprioception'],n)
        return self.feedback(call_id,dict(**result,body=self.current()))

    def delivery(self,wire,response):
        # A request alone cannot prove receipt. No invented server receive timestamp.
        ids=[m['tool_call_id'] for m in wire['messages'] if 'tool_call_id' in m]
        ok=bool(response.get('choices')) and not response.get('error')
        self.event('delivery',receipt_ids=ids,accepted_response=ok,receive_time=None,
                   wire=digest(json.dumps(wire).encode()))

    def close(self):
        self.event('end',locked=self.log.locked,unknown=self.unknown)
        self.log.file.close()

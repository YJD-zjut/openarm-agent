"""Explicit pixel-watch scope for existing isolated sensor workers.

No geometry grants or load inference. Reuse the original verified loaded state
and OSC braking implementation. Legacy cue transfers keep their old scope.
"""
from r04b_watchdog import validate


def accept(cmd, *, legacy_transfer, sensor, continuous, closed, facts):
    if 'watch_pixel' not in cmd:return False
    validate(cmd['watch_pixel'])
    if set(cmd)!={'xyz','quat','watch_pixel'}:
        raise ValueError('watched translation only')
    if not (continuous and (legacy_transfer or sensor) and closed and
            facts==dict(empty=False,supported=False,opposed_recent=True)):
        raise ValueError('watch requires verified airborne hold and supported worker')
    return True


class MonitoredMotion:
    """Optional existing direct move delegation, never an autonomous actuator."""
    @property
    def model_tools(self):
        from r01_short import tool
        tools=super().model_tools
        if self.diagnostic:return tools
        return tools+[tool('monitor_next_move',
            'Optionally monitor one agentview pixel during your next direct move. Select it from the current snapshot. Any RGB change requests braking at the measured pose under existing controls. This does not identify objects or determine task success. Only verified airborne holds are supported. A new state invalidates this unstarted request. Use ordinary move afterward; new decisions after its receipt remain yours. Replaces an unstarted monitor.',
            dict(snapshot_id=dict(type='string'),pixel=dict(type='array',items=dict(type='integer'),minItems=2,maxItems=2)),['snapshot_id','pixel'])]

    def actor(self,cid,name,args):
        if name=='monitor_next_move' and not self.diagnostic:
            if not cid or cid in self.seen:raise ValueError('duplicate call')
            self.seen.add(cid)
            self.event('monitor_request',call_id=cid,args=args)
            try:
                if self.unknown or self.readonly or self.log.inflight:raise ValueError('unconfirmed state')
                state=self.current();snap=self.snapshot
                if not (snap and set(args)=={'snapshot_id','pixel'} and
                        snap['snapshot_id']==args['snapshot_id'] and snap['state_id']==state['id']):
                    raise ValueError('current observation required')
                from r04b_watchdog import sample,validate
                validate(dict(pixel=args['pixel'],rgb=[0,0,0]))
                spec=dict(pixel=args['pixel'],rgb=sample(self.arm.data['agentview'],args['pixel']))
                validate(spec)
                self.pending_monitor=dict(state=state['id'],snapshot=args['snapshot_id'],spec=spec,call=cid)
                result=dict(status='read',scheduled=self.pending_monitor,
                            scope='Next direct move only. Not a task conclusion, load confirmation or execution permission.')
            except ValueError as exc:result=dict(status='not_started',reason=str(exc))
            self.event('monitor_scheduled',call_id=cid,result=result)
            return self.feedback(cid,result)
        pending=getattr(self,'pending_monitor',None)
        if name!='move' or not pending:return super().actor(cid,name,args)
        self.pending_monitor=None
        state=self.current()
        if not (self.snapshot and pending['state']==state['id'] and
                pending['snapshot']==self.snapshot['snapshot_id']):
            self.event('monitor_expired',call_id=cid,request=pending)
            # A stale optional monitor cannot silently degrade into an
            # unmonitored action the model expected to be monitored.
            if not cid or cid in self.seen:raise ValueError('duplicate call')
            self.seen.add(cid)
            return self.feedback(cid,dict(status='not_started',dispatched=False,reason='monitor source changed; select again or request ordinary move'))
        self.active_monitor=pending
        self.event('monitor_attached',call_id=cid,request=pending)
        try:return super().actor(cid,name,args)
        finally:self.active_monitor=None

    def prepare_motion(self,name,args,state):
        target,cmd,steps=super().prepare_motion(name,args,state)
        active=getattr(self,'active_monitor',None)
        if name=='move' and active:
            from r01_a11_guard import reserve
            cmd=dict(cmd,watch_pixel=active['spec'])
            return dict(target,watch_pixel=active['spec']),cmd,reserve(cmd)
        return target,cmd,steps

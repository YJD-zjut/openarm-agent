"""Isolated Panda R08-F. Delegate an approach through the ordinary actor.

Use the public ORA contact-route choice on the tangential distance and the
MoveIt Task Constructor Connect then relative Lower decomposition. The final
normal motion is still EvoRUA's measured lower_until_support, not a simulated
attachment, an open-gripper request or a success decision.
"""
from copy import deepcopy
from time import monotonic
from uuid import uuid4
from .upstream.ora import paths,route
from .ora_transit import section


def stage(state,cmd):
    # Explicit accuracy specifications stay with the original primitive.
    if set(cmd)!={'xyz','quat','until_support'} or cmd.get('until_support') is not True:return None
    xy=cmd['xyz'][:2]
    if xy==state['eef'][:2] or not cmd['xyz'][2]<state['eef'][2]:return None
    start=[*state['eef'],*state['quat']]
    high=[*xy,state['eef'][2],*cmd['quat']]
    line=paths.line(start,high)
    if line.angle_rad>section()['max_rotation_rad']:return None
    mode=route.choose('contact_approach',{'hand':line},staged_available=True)
    if mode!='staged':return None
    return dict(start=start,high=high,goal=[*cmd['xyz'],*cmd['quat']],mode=mode,
                length_m=line.length_m,angle_rad=line.angle_rad)


def held(x):
    return (x.get('status')=='confirmed' and x.get('locked') is False and
            x.get('contact_checks')==dict(empty=False,supported=False,opposed_recent=True))


def preview(arm,snapshot,x,plan):
    """A measured-load advisory, never substitute depth for physical protection."""
    if (not snapshot or snapshot['state_id']!=x['id'] or x['steps']!=int(arm.data['steps'])):
        return dict(status='no_current_image')
    from .carry_view import LoadView
    try:
        view=LoadView((arm.run/'source.xml').read_bytes(),arm.data,closed=True)
        if view.start!=plan['start']:return dict(status='different_start')
        return dict(status='sampled',source=view.source,
                    level=view.segment(view.start,plan['high']))
    except (OSError,ValueError,KeyError,ArithmeticError,RuntimeError) as exc:
        return dict(status='unavailable',reason=type(exc).__name__)


def advisory(evidence):
    if not evidence:return None
    level=evidence.get('level',{})
    return dict(status=level.get('status',evidence['status']),
                measured_clearance_m=(level.get('worst') or {}).get('clearance_m'),
                scope='Pre-transfer depth estimate for visible held surfaces. No collision guarantee.')


class TransferRoute:
    @property
    def model_tools(self):
        tools=deepcopy(super().model_tools)
        for row in tools:
            f=row['function']
            if f['name']=='gripper' and getattr(self,'stable_directory',False):
                f['description']+=(' Default supported opening holds the wrist at its measured starting '
                                   'pose using OSC feedback unless an explicit control is selected.')
            if f['name']!='lower_until_support':continue
            f['parameters']['properties']['route']=dict(type='string',enum=['auto','direct'])
            f['description']+=(
                ' Route auto (default) may observe and first carry level to distant XY, then descend '
                'at the reached XY after rechecking the grasp. Route direct keeps the original '
                'single descent. No automatic release. Check returned parts and actual support.')
        return tools

    def actor(self,cid,name,args):
        if (name!='lower_until_support' or type(args) is not dict or self.diagnostic or
                self.unknown or self.readonly or self.log.inflight or getattr(self,'read_program',False)
                or getattr(self,'_transferring',False)):
            return super().actor(cid,name,args)
        if not cid or cid in self.seen:raise ValueError('duplicate transport')
        mode=args.get('route','auto')
        if mode not in ('auto','direct'):return super().actor(cid,name,args)
        original={k:v for k,v in args.items() if k!='route'}
        if mode=='direct':return super().actor(cid,name,original)
        x=self.current()
        try:
            # Resolve relative rotations once. The real actor independently
            # validates every resulting absolute motion at its own dispatch.
            plan=stage(x,self.prepare_motion(name,original,x)[1]) if held(x) else None
        except (TypeError,ValueError,KeyError,OverflowError):
            plan=None
        if not plan:return super().actor(cid,name,original)
        self.seen.add(cid)
        parent=getattr(self,'active_id',None)
        self.event('g2_intent',cid=cid,parent=parent,tool=name,args=args,
                   source='delegated' if parent else self.source)
        self.active_id=cid
        self._transferring=True
        try:
            ref=self.log.decide(self.log.obs,self.source,dict(name=name,args=args,call_id=cid,
                                    state_id=x['id'],transport='staged'))
            r=self._transfer(cid,ref,x,plan)
            self.event('g2_result',cid=cid,parent=parent,status=r['status'],execution=None)
            return r
        finally:
            self.active_id=parent
            self._transferring=False

    def _transfer(self,cid,ref,x,plan):
        task=self.active_task_event
        parts=[]
        evidence=None
        def ready():
            return (not self.unknown and not self.diagnostic and not self.readonly and
                    not self.log.inflight and self.active_task_event==task and
                    monotonic()+self.arm.wait_seconds<self.deadline)
        def send(name,args):
            key=uuid4().hex
            self.event('carry_phase',cid=key,parent=cid,decision=ref,method=name,args=args,task=task)
            r=super(TransferRoute,self).actor(key,name,args)
            parts.append(dict(call_id=key,tool=name,status=r['status'],
                     execution=r.get('execution'),reason=r.get('reason')))
            if name=='observe' and r['status']=='read':
                from r01_short import view
                self.program_frames.append(view(self))
            if getattr(self,'extra',None):
                self.program_frames.append(self.extra)
                self.extra=None
            return r
        def stop(status,reason=None):
            if self.unknown:status='unknown'
            if status=='not_started' and any(p['execution'] for p in parts):status='partial'
            return self.feedback(cid,dict(status=status,reason=reason,components=parts,
               transport='staged',requested=plan['goal'],
               depth_advisory=advisory(evidence),
               body=None if self.unknown else self.current()))
        if not ready():return stop('not_started','state unavailable before transport')
        if not self.snapshot or self.snapshot.get('state_id')!=x['id']:
            r=send('observe',{})
            if r['status']!='read':return stop(r['status'],r.get('reason'))
        if not ready() or self.current()!=x:return stop('not_started','changed transfer start')
        evidence=preview(self.arm,self.snapshot,x,plan)
        self.event('carry_plan',cid=cid,decision=ref,task=task,state=x['id'],plan=plan,
                   snapshot=(self.snapshot or {}).get('snapshot_id'),advisory=evidence)
        if not ready() or self.current()!=x:return stop('not_started','changed before carry')
        r=send('move',dict(frame='world',xyz_m=plan['high'][:3],
                           orientation=dict(quat_xyzw=plan['high'][3:])))
        if r['status']!='motion_completed':return stop(r['status'],r.get('reason'))
        if not ready():return stop('partial','no further delegation')
        current=self.current()
        if (not held(current) or not r.get('execution') or r.get('body')!=current or
                current['steps']<=x['steps'] or current['id']==x['id']):
            return stop('partial','airborne transport not confirmed')
        if current['eef'][2]<=plan['goal'][2]:return stop('partial','no remaining descent')
        r=send('lower_until_support',dict(xyz_m=[*current['eef'][:2],plan['goal'][2]],
                                        orientation=dict(quat_xyzw=plan['goal'][3:])))
        return stop(r['status'],r.get('reason'))

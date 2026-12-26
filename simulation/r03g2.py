"""R03-G2 opt-in Panda. Same worker permissions, single writer, no evaluator channel."""
from copy import deepcopy
import json
from r03g_delegate import Sweep
from r01_v2_count import count
from harness01.context import compact
from r03d_support import validate

WINDOW=32768

def fit(n,preferred=4096):
    if not 0<n<WINDOW:raise ValueError('context exhausted')
    return min(preferred,WINDOW-n)

def tools_for(items):
    out=deepcopy(items)
    for t in out:
        f=t['function']
        p=f['parameters']
        k=f['name']
        if k=='move':
            p['properties']['continuation']=dict(type='string',enum=['contact_checked'])
            f['description']+=' Optional continuation=contact_checked permits a new decision after a fully audited loaded 54-step convergence miss. All contact samples must confirm the same opposed airborne load, unchanged controller state and no guard error. Partial is not success.'
            f['description']+=' The lower clearance remains an installation-specific precheck; workspace_upper_z is a conservative robot-link upper bound, not reachable-pose assurance. '
            f['description']+=' Long translations use checked straight subgoals with intermediate feedback. Stops on incomplete segment; inspect remaining goal.'
        if k=='preview_move':
            p['properties']['continuation']=dict(type='string',enum=['contact_checked'])
            f['description']+=' Single-segment preview only (up to 0.5 m).'
        if k=='gripper':
            p['properties']['drive_steps']=dict(type='integer',minimum=1)
            p['properties']['stabilize_release']=dict(type='boolean')
            p['properties']['release_control']=dict(type='string',enum=['zero_increment'])
            p['properties']['release_continuity']=dict(type='string',enum=['hand_or_table','supported_open'])
            f['description']+=' supported_open additionally requires zero_increment, confirmed table contact at dispatch and measured hand drift within pad half-length. Table support remains measured, not presumed. '
            f['description']+=' Optional release_continuity=hand_or_table requires initial table support; during opening permits table or confirmed opposed-hand carriage within existing relative-motion scope. Records actual table support separately; if neither remains confirmed the guard stops.'
            f['description']+=' Optional release_control=zero_increment opens with zero arm increments instead of tracking a fixed measured pose. Requires confirmed table support at dispatch; it may be combined with either continuity mode. supported_open requires this control option, but zero_increment alone does not select a continuity mode. Motion may drift; independent guard remains.'
            f['description']+=' Alternative stabilize_release=true counters measured velocity using existing OSC dynamics. It is mutually exclusive with release_control, so cannot be combined with release_control=zero_increment or release_continuity=supported_open. Same contact guard; success unknown until feedback.'
            f['description']=f['description'].replace('12 steps.', 'Default 12 steps, keeps driving during moves. Optional drive_steps pulses open/close for that many control updates, then keeps jaw target in moves. Measure gap; no exact opening guarantee.')
        if k=='maintain_pose':
            p['properties']['steps'].pop('maximum',None)
            f['description']=f['description'].replace('Finite segment, 1 to 54 control steps','Positive integer steps in reconciled segments of up to 54 control steps')
        if k in ('move','preview_move'):
            f['description']=f['description'].replace('single axis uses minimal rotation','single axis minimizes rotation by default; free_roll=true permits bounded joint IK roll selection')
            p['properties']['orientation']['properties']['free_roll']=dict(type='boolean')
        if k=='recall':
            f['description']='Read historical text or dual camera observation by original message index (dual indices also work with past_view). A successful detail TOOL receipt index also retrieves its original image. Historical only, never current authorization.'
        if k=='lower_until_support':
            o=next(x['function'] for x in out if x['function']['name']=='move')
            p['properties']['orientation']=deepcopy(o['parameters']['properties']['orientation'])
            p['required']=['xyz_m']
            f['description']+=' Omit rotation to preserve current tool orientation, or specify yaw_world_rad or orientation as for move.'
        if k=='workspace':
            f['description']=f['description'].replace('latest image delivered','all observed frames delivered')
        if k=='follow_plan':
            f['description']=f['description'].replace('Assumes contents of initial box move together.', 'Requires one visible connected component near both pads, within the declared box. Extra fragments need dual prior free space and pad proximity or adjacent color-consistent pixels. Include observed sides in bounds. Attachment is uncertain. Swept convex hulls may overestimate interference.')
            f['description']+=' OSC tracks goals, not exact predicted joints. Carry is a screened direct goal, not obstacle avoidance.'
    return out

class Session(Sweep):
    g2=True

    def __init__(self,*args,http_seconds=75,ready_seconds=30,sandbox=(2,96,5,65536),**kw):
        if http_seconds is None and not getattr(self,'engine_window',False):
            raise ValueError('unbounded HTTP requires local engine window mode')
        limits=(ready_seconds,*sandbox) if http_seconds is None else (http_seconds,ready_seconds,*sandbox)
        if len(sandbox)!=4 or any(type(v)!=int or v<=0 for v in limits):
            raise ValueError('host policy requires finite positive integers')
        self.request_limits=dict(timeout=http_seconds)
        self.sandbox_limits=tuple(sandbox)
        self.program_frames=[]
        super().__init__(*args,**kw)
        self.arm.wait_seconds=ready_seconds
        self.event('host_limits',http=http_seconds,ready_after_init=ready_seconds,sandbox=list(sandbox))

    @property
    def model_tools(self):
        out=tools_for(super().model_tools)
        for item in out:
            f=item['function']
            if f['name']=='workspace':
                f['description']+=' Sandbox CPU %ds, memory %d MiB, output wait %ds, JSON chars %d per message.'%getattr(self,'sandbox_limits',(2,96,5,65536))
        return out

    def current(self):
        x=super().current()
        if 'contact_invalid' in self.arm.data:
            x['contact_checks']=dict(empty=None,supported=None,opposed_recent=None)
            x['contact_validity']=dict(current='unknown',**json.loads(str(self.arm.data['contact_invalid'])))
            x['locked']=True
        return x

    def capture(self):
        r=super().capture()
        if r['body']['contact_checks']['empty']:
            self.background_id=r['snapshot_id']
            self.load_background={c+i:self.arm.data[c+i].copy() for c in
                ('agentview','robot0_eye_in_hand') for i in ('_z','_K','_T')}
        return r

    def indexed(self,w):
        head=w['messages'][0]
        head['content']=head['content'].replace('Historical dual view indices:', 'Historical dual views via past_view(index) or recall(index):')
        ids={c['id'] for m in self.history for c in m.get('tool_calls') or [] if c['function']['name']=='detail'}
        refs={i:m['tool_call_id'] for i,m in enumerate(self.history)
              if m['role']=='tool' and m.get('tool_call_id') in ids and json.loads(m['content']).get('status')=='read'}
        if refs:
            w['messages'][0]['content']+=' Historical detail receipt indices for recall(index): '+json.dumps(refs)
        return w

    def prepare_context(self,payload,spent):
        # Choose the least lossy representation by the actual multimodal template.
        # Pass no spend-based signal to the historical projection chain.
        self.project=False
        w=self.indexed(super().prepare_context(payload,spent))
        n=count(compact(w))
        orig=n
        if n+payload['max_tokens']>WINDOW and any(m['role']=='assistant' for m in payload['messages']):
            self.project=True
            short=self.indexed(super().prepare_context(payload,spent))
            size=count(compact(short))
            if size<n:
                w,n=short,size
        if n+payload['max_tokens']>WINDOW and self.project:
            # Keep the complete latest round and last dual view. Only shorten
            # the historical directory, never renumber the recall archive.
            from r03g2_context import directory
            candidate=directory(short,self.history)
            if candidate:
                size=count(compact(candidate))
                if size<n:
                    self.event('paged_history',prior=n,selected=size,records=len(self.history))
                    w,n=candidate,size
        self.event('capacity_choice',full=orig,selected=n,compressed=n<orig,window=WINDOW,spent_prior=spent)
        return dict(w,max_tokens=fit(n,payload['max_tokens']))

    def prepare_motion(self,name,args,state):
        if getattr(self,'phase_check',False) and name=="gripper" and isinstance(args,dict) and args.get("release_continuity")=="supported_open":
            from r04b_support import check
            from r01_d046 import check_prefix
            row=check_prefix(self.arm.run,self.prefix46)[-1]
            check(args,row.get("table_phases"),state["time"])
        if name=='move' and isinstance(args,dict) and 'continuation' in args:
            if args['continuation']!='contact_checked' or state['contact_checks']!=dict(empty=False,supported=False,opposed_recent=True):
                raise ValueError('confirmed airborne opposed load required')
            target,cmd,n=self.prepare_motion(name,{k:v for k,v in args.items() if k!='continuation'},state)
            cmd=dict(cmd,continuation='contact_checked')
            return dict(target,continuation='contact_checked'),cmd,n
        if name=='gripper' and isinstance(args,dict) and ('drive_steps' in args or 'stabilize_release' in args or 'release_control' in args or 'release_continuity' in args):
            from r01_a11_guard import reserve
            if 'stabilize_release' in args and 'release_control' in args:raise ValueError('choose one release control')
            target,cmd,_=super().prepare_motion(name,{k:v for k,v in args.items() if k not in ('drive_steps','stabilize_release','release_control','release_continuity')},state)
            cmd=dict(cmd,**{k:args[k] for k in ('drive_steps','stabilize_release','release_control','release_continuity') if k in args})
            return cmd,cmd,reserve(cmd)
        if name=='maintain_pose' and getattr(self,'held_reference',None) is not None:
            from limits13 import preflight
            import numpy as np
            t,cmd,n=super().prepare_motion(name,args,state)
            p=deepcopy(self.held_reference)
            preflight(np.array(state['eef']),[np.array(p['xyz'])],state['base_z'],state['surface'],upper=state.get('workspace_upper_z'))
            return dict(p,reference=args['reference']),dict(p,hold_steps=n),n
        if name=='move' and isinstance(args,dict) and isinstance(args.get('orientation'),dict) and 'free_roll' in args['orientation']:
            from r03g2_motion import free_roll
            o=dict(args['orientation'])
            flag=o.pop('free_roll')
            if type(flag)!=bool or set(o) not in ({'approach_world'},{'closing_world'}):
                raise ValueError('free_roll requires exactly one axis')
            args=dict(args,orientation=o)
            if flag:
                t,_,_=super().prepare_motion(name,dict(args,orientation=dict(quat_xyzw=state['quat'])),state)
                q,audit=free_roll(self.arm.run/'actual.xml',self.arm.data,t['xyz'],*next(iter(o.items())))
                self.event('axis_resolution',requested=o,selected=q,**audit)
                args=dict(args,orientation=dict(quat_xyzw=q))

        if name=='lower_until_support':
            if not isinstance(args,dict) or set(args)-{'xyz_m','orientation','yaw_world_rad','motion_criteria'}:
                raise ValueError('world descent only')
            a=dict(args,frame='world')
            if 'orientation' not in a and 'yaw_world_rad' not in a:
                a['orientation']=dict(quat_xyzw=state['quat'])
            target,cmd,n=self.prepare_motion('move',a,state)
            cmd=dict(cmd,until_support=True)
            validate(cmd,state,state['contact_checks'],1)
            return dict(target,until_support=True),cmd,n
        return super().prepare_motion(name,args,state)

    def long_move(self,cid,cmd):
        import numpy as np
        from uuid import uuid4
        from r03g_delegate import absolute
        from scipy.spatial.transform import Rotation,Slerp
        if not cid or cid in self.seen or self.unknown or self.log.inflight:raise RuntimeError('unconfirmed sequence')
        self.seen.add(cid)
        x=self.current()
        start=np.asarray(x['eef'])
        distance=np.linalg.norm(start-cmd['xyz'])
        n=int(np.ceil(distance/.5))
        if distance/n+.003>.5:n+=1
        rot=Slerp([0,1],Rotation.from_quat([x['quat'],cmd['quat']]))
        records=[]
        self.event('split_goal',cid=cid,goal=cmd,count=n)
        for i in range(1,n+1):
            goal=cmd if i==n else dict(xyz=(start+(cmd['xyz']-start)*(i/n)).tolist(),quat=rot(i/n).as_quat().tolist())
            child=uuid4().hex
            self.event('split_child',parent=cid,child=child,goal=goal)
            r=super().actor(child,'move',absolute(goal))
            records.append(dict(status=r['status'],execution=r.get('execution'),goal=goal))
            if r['status']!='motion_completed' or self.unknown or self.current()['locked']:break
        return self.feedback(cid,dict(r,components=records,requested_goal=cmd,
                          status_scope='last subgoal only; earlier effects persist'))

    def hold(self,cid,a):
        from uuid import uuid4
        if not cid or cid in self.seen or self.unknown or self.log.inflight:raise RuntimeError('unconfirmed hold')
        self.seen.add(cid)
        left=a['steps']
        records=[]
        try:
            x=self.current()
            if a['reference']=='current_state':
                self.held_reference=dict(xyz=x['eef'],quat=x['quat'])
            while left:
                n=min(54,left)
                r=self.actor(uuid4().hex,'maintain_pose',dict(a,steps=n))
                records.append(dict(status=r['status'],execution=r.get('execution'),requested=n))
                if r['status']!='motion_completed' or self.unknown:break
                if r['body']['steps']-x['steps']!=n:raise RuntimeError('unconfirmed hold length')
                left-=n
                x=r['body']
                if x['locked']:break
            return self.feedback(cid,dict(r,components=records,requested_steps=a['steps'],
                confirmed_whole_segment_steps=a['steps']-left,status_scope='last segment; earlier effects persist'))
        finally:
            self.held_reference=None

    def actor(self,cid,name,a):
        parent=getattr(self,'active_id',None)
        self.event('g2_intent',cid=cid,parent=parent,tool=name,args=a,source=self.source if not parent else 'delegated')
        self.active_id=cid
        try:
            if (name=='recall' and type(a)==dict and set(a)=={'index'} and type(a['index'])==int
                    and 0<=a['index']<len(self.history) and self.camera_pair(self.history[a['index']])):
                self.event('historical_alias',cid=cid,via='past_view',index=a['index'])
                name='past_view'
            long=None
            if (name=='move' and not self.diagnostic and not self.readonly and not self.unknown
                    and not getattr(self,'read_program',False) and type(a)==dict):
                from r03g2_motion import split_target
                try:long=split_target(self,a)
                except (ValueError,TypeError,OverflowError):pass  # ordinary call reports exact preflight failure
            if long:
                r=self.long_move(cid,long)
            elif (name=='maintain_pose' and not self.diagnostic and not self.readonly and not getattr(self,'read_program',False)
                    and type(a)==dict and set(a)=={'reference','steps'} and type(a['steps'])==int and a['steps']>54):
                r=self.hold(cid,a)
            else:r=super().actor(cid,name,a)
            self.event('g2_result',cid=cid,parent=parent,status=r['status'],execution=r.get('execution'))
            return r
        finally:self.active_id=parent

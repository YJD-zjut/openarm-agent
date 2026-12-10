#!/usr/bin/env python3
"""Execute one reviewed pose through existing MoveIt and frozen six-dimensional loop.
Default is file-only validation. Requires sourced ROS environment for --execute.
"""
import argparse, base64, csv, hashlib, json, signal, subprocess, sys, time
from pathlib import Path
from urllib.request import urlopen
import numpy as np
import yaml
# User approved 2026-12-03: measured trajectory-start deviation only.
TRAJECTORY_START_TOLERANCE_RAD = .01
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'scripts')]
from execution.moveit_pose6d import run_chain, pose_matrix, assert_no_incident


def read(path): return json.loads(Path(path).read_text())
def save(path, data): Path(path).write_text(json.dumps(data, indent=2))
def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def collision_scene_context(scene):
    """Immutable collision context; measured joints are checked separately."""
    from copy import deepcopy
    scene=deepcopy(scene)
    scene.get('robot_state',{}).pop('joint_state',None)
    def canonical(v):
        if isinstance(v,dict):return {k:canonical(x) for k,x in v.items() if k!='stamp'}
        if isinstance(v,list):return [canonical(x) for x in v]
        return v
    return canonical(scene)


def physical_reference_samples(nominal,seeded,actual):
    """Check measured joints and desired physical reference, not MIT setpoints.

    Seeded commands compensate holding bias. FK(command) is not predicted
    physical geometry. Command bounds and runtime tracking guards remain owned
    by prepare/correct; this routine does not grant execution permission.
    """
    nominal=np.asarray(nominal,float);seeded=np.asarray(seeded,float);actual=np.asarray(actual,float)
    if nominal.ndim!=2 or nominal.shape[1]!=7 or nominal.shape!=seeded.shape or actual.shape!=(7,) or not np.isfinite(np.r_[nominal.ravel(),seeded.ravel(),actual]).all():
        raise ValueError('invalid_physical_collision_reference')
    # Preserve the exact FK configurations used for support-path clearance.
    # Rounding only this sample list changed the start by ~1e-11rad and made
    # the strict no-deeper comparison disagree with its own unrounded anchor.
    # Exact deduplication is sufficient; no collision epsilon is introduced.
    return np.unique(np.r_[actual[None,:],nominal],axis=0)


def validate_files(args):
    assert_no_incident(args.plan.parent)
    plan, data, review = read(args.plan), read(args.goal), read(args.review)
    goal = pose_matrix(data['key_tcp_poses'][args.goal_key])
    if plan.get('planning_only') is not True or plan.get('error_code') != 1:
        raise ValueError('successful_plan_required')
    if review.get('plan_sha256') != digest(args.plan) or review.get('goal_sha256') != digest(args.goal):
        raise ValueError('review_hash_mismatch')
    if review.get('goal_key') != args.goal_key or not review.get('request_id'):
        raise ValueError('review_goal_or_request_missing')
    # Review covers BOTH the MoveIt path and actual-to-goal correction corridor.
    # It is not inferred from MoveIt SUCCESS or from a model's skill proposal.
    runtime_review = (review.get('correction_corridor_policy') == 'check_actual_bound_after_moveit_before_motion'
                      and getattr(args,'check_live_corridor',False))
    if review.get('trajectory_and_correction_authorized') is not True or not (review.get('correction_corridor_reviewed') is True or runtime_review):
        raise ValueError('combined_path_review_required')
    if not review.get('target_revision'):
        raise ValueError('target_revision_required')
    return goal, review


class HardwareHooks:
    def __init__(self, args, goal):
        self.a, self.goal = args, goal
        self.out = args.output.resolve()
        self.out.mkdir(parents=True, exist_ok=True)
        self.end_ns = None

    def planning_scene_signature(self):
        """One scene read, not another trajectory check."""
        import rclpy
        from scene.ros_backend import MoveItSceneBackend
        own=not rclpy.ok()
        if own:rclpy.init()
        node=rclpy.create_node('prepared_correction_scene_identity')
        try:scene=MoveItSceneBackend(node,timeout_sec=4.).read(planning_context=True)
        finally:
            node.destroy_node()
            if own:rclpy.shutdown()
        # Robot feedback is checked through the measured collision state below.
        # It is not immutable world geometry (one encoder tick must not look like
        # a moved table). Keep attachments, ACM and transforms in this identity.
        context=collision_scene_context(scene)
        signature=hashlib.sha256(json.dumps(context,sort_keys=True).encode()).hexdigest()
        save(self.out/('scene_context_'+signature+'.json'),context)
        return signature

    def current_other_joint_positions(self):
        import rclpy
        from sensor_msgs.msg import JointState
        own=not rclpy.ok()
        if own:rclpy.init()
        node=rclpy.create_node('prepared_correction_joint_context');states=[]
        sub=node.create_subscription(JointState,'/joint_states',states.append,10)
        try:
            deadline=time.monotonic()+3
            while not states and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.05)
            if not states:raise RuntimeError('collision_joint_state_missing')
            return {n:float(p) for n,p in zip(states[-1].name,states[-1].position)
                    if n not in self.model.joint_names}
        finally:
            node.destroy_node()
            if own:rclpy.shutdown()

    def preparation_sources(self):
        paths=[Path(__file__),ROOT/'scripts/prepare_fixed_pose_reference.py',
            ROOT/'src/planning/compensation_aware_reference.py',ROOT/'scripts/mit_operating_monitor.py',
            ROOT/'scripts/cartesian_outer_passive_guard.py',
            ROOT/'integrations/codex_openarm_mcp/execution_worker/support_departure.py',
            ROOT/'config/pose6d_timing_envelope.json',ROOT/'generated/v10_bimanual_stock_gravity.urdf',self.a.config,self.a.binary]
        return {str(p):digest(p) for p in paths}

    def export_prepared(self, directory):
        """Immutable files in this new bundle, not a global trajectory cache."""
        import shutil
        directory=Path(directory);directory.mkdir();files={}
        for name in ('reference.csv','bound.yaml','correction_binding.json','runtime_correction_corridor.json'):
            shutil.copyfile(self.out/name,directory/name);files[name]=digest(directory/name)
        save(directory/'prepared.json',{'files':files,'source_hashes':self.preparation_sources(),
            'scene_signature':self.preparation_scene,'duration_s':self.duration,
            'motion_seconds':self.a.motion_seconds,'driver_pid':self.a.driver_pid,
            'goal':self.goal.tolist(),'adaptive_timing':getattr(self.a,'adaptive_timing',False)})

    def reuse_prepared(self, directory, current):
        """Reuse the checked nominal path; validate the new actual sample."""
        import shutil
        directory=Path(directory);start=time.monotonic()
        try:
            data=read(directory/'prepared.json')
            if data['driver_pid']!=current['driver_pid'] or data['goal']!=self.goal.tolist():raise ValueError('identity_or_goal_changed')
            if data['source_hashes']!=self.preparation_sources():raise ValueError('preparation_source_changed')
            for name,sha in data['files'].items():
                if name not in ('reference.csv','bound.yaml','correction_binding.json','runtime_correction_corridor.json') or digest(directory/name)!=sha:raise ValueError('prepared_artifact_changed')
            binding=read(directory/'correction_binding.json')
            if np.max(abs(np.array(current['actual_q'])-binding['actual_rad']))>=.003:raise ValueError('actual_anchor_changed')
            from j4_terminal_test import position_codes
            if not np.array_equal(position_codes(current['wire_q']),position_codes(binding['wire_rad'])):raise ValueError('holding_command_changed')
            if data['scene_signature']!=self.planning_scene_signature():raise ValueError('collision_context_changed')
            reference=np.loadtxt(directory/'reference.csv',delimiter=',',skiprows=1)
            nominal=reference[:,1:];seed=np.array(binding['wire_rad'])-binding['actual_rad']
            reviewed=read(directory/'runtime_correction_corridor.json')
            # Any changed non-arm joint requires the WHOLE path to be checked
            # with its current measurement, without a new tolerance or waiver.
            self._current_sample_only=(reviewed.get('other_joint_positions') is not None
                and reviewed['other_joint_positions']==self.current_other_joint_positions())
            self._reviewed_other_joint_positions=reviewed.get('other_joint_positions')
            try:self.check_live_correction_corridor(nominal,nominal+seed)
            finally:
                self._current_sample_only=False
                self._reviewed_other_joint_positions=None
            if data['scene_signature']!=self.planning_scene_signature():raise ValueError('collision_context_changed_during_reuse')
            shutil.copyfile(directory/'reference.csv',self.out/'reference.csv')
            config=yaml.safe_load((directory/'bound.yaml').read_text())
            config['cartesian_position_outer_loop']['ros__parameters'].update(reference_csv=str(self.out/'reference.csv'),log=str(self.out/'motion.csv'))
            (self.out/'bound.yaml').write_text(yaml.safe_dump(config));save(self.out/'correction_binding.json',binding)
            self.duration=data['duration_s'];self.a.motion_seconds=data['motion_seconds']
            save(self.out/'preparation_reuse.json',{'reused':True,'full_prepare_count':0,'current_sample_rechecked':True,'elapsed_s':time.monotonic()-start})
            return True
        except (OSError,ValueError,KeyError,RuntimeError) as error:
            save(self.out/'preparation_reuse.json',{'reused':False,'reason':str(error),'elapsed_s':time.monotonic()-start})
            return False

    def command(self, argv, name, timeout=45):
        with (self.out/(name+'.log')).open('w') as f:
            subprocess.run(list(map(str, argv)), cwd=ROOT, stdout=f, stderr=subprocess.STDOUT,
                           check=True, timeout=timeout)

    def snapshot(self, name):
        with urlopen(self.a.bridge+'/observation/local_rgbd', timeout=8) as f: d=json.load(f)
        if d['joint_state']['name'] != [f'openarm_right_joint{i}' for i in range(1,8)]:
            raise RuntimeError('joint_order_mismatch')
        if len(d['joint_state']['position'])!=7 or not np.isfinite(d['joint_state']['position']).all():
            raise RuntimeError('invalid_actual_joints')
        stamp=d['joint_state']['stamp_ns']
        if not 0 <= time.time_ns()-stamp < 500_000_000:
            raise RuntimeError('joint_state_stale')
        image=d['image']
        if not 0 <= time.time_ns()-image['received_unix_ns'] < 500_000_000:
            raise RuntimeError('camera_stale')
        (self.out/(name+'.jpg')).write_bytes(base64.b64decode(image['data_base64'], validate=True))
        save(self.out/(name+'.json'), d)
        return d

    def preflight(self):
        from controllers.serial_chain_kinematics import SerialChainKinematics
        self.model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
        d=self.snapshot('before');p=read(self.a.plan)
        actual=np.array(d['joint_state']['position'])
        if len(actual)!=7 or not np.isfinite(actual).all(): raise RuntimeError('invalid_actual_joints')
        # A reviewed retained-command trajectory deliberately starts at command,
        # not feedback. Validate physical start against its separate actual anchor.
        start=p.get('command_continuity',{}).get('actual_start',p['points'][0]['positions'])
        if np.max(abs(actual-np.array(start)))>=TRAJECTORY_START_TOLERANCE_RAD:
            raise RuntimeError('trajectory_start_changed')
        endpoint=self.model.forward(p['points'][-1]['positions'])
        from scipy.spatial.transform import Rotation
        if np.linalg.norm(endpoint[:3,3]-self.goal[:3,3])>.00011 or Rotation.from_matrix(endpoint[:3,:3].T@self.goal[:3,:3]).magnitude()>.0011:
            raise RuntimeError('moveit_and_pose6d_goal_mismatch')
        return d

    def moveit(self):
        self.command([sys.executable,ROOT/'scripts/execute_reviewed_pregrasp_moveit.py',self.a.plan,self.out/'moveit','--trajectory-only'],'moveit',90)
        return read(self.out/'moveit/execution.json')

    def feedback(self): return self.snapshot('after_moveit')

    def handoff(self):
        self.command([sys.executable,ROOT/'scripts/handoff_retained_jtc_to_forward.py','--output',self.out/'handoff'],'handoff')
        h=read(self.out/'handoff/handoff_result.json')
        if h.get('switch_ok') is not True: raise RuntimeError('handoff_failed')
        self.retained=h['retained_reference_rad']
        return h

    def prepare(self, goal):
        from run_right_pose6d_steps import capture
        from prepare_fixed_pose_reference import plan
        began=time.monotonic()
        self.preparation_scene=self.planning_scene_signature() if getattr(self.a,'check_live_corridor',False) else None
        actual,wire=capture(self.out/'anchor_receiver',self.retained)
        t=self.model.forward(actual)
        fixed_ik_failure=None;generation={}
        adaptive=getattr(self.a,'adaptive_timing',False)
        holds={'start_hold':0. if adaptive else 2.,'end_hold':6.}
        nominal_path=getattr(self.a,'nominal_reference_path',None)
        reference=None
        if nominal_path:
            candidate_reference=np.loadtxt(nominal_path,delimiter=',')
            from scipy.spatial.transform import Rotation
            endpoint=self.model.forward(candidate_reference[-1,1:])
            endpoint_matches=(np.linalg.norm(endpoint[:3,3]-goal[:3,3])<=.0001
                and Rotation.from_matrix(endpoint[:3,:3].T@goal[:3,:3]).magnitude()<=np.deg2rad(.1))
            if endpoint_matches and np.array_equal(candidate_reference[0,1:],actual):
                reference=candidate_reference
                # Restore the existing finite settling tail; never truncate motion.
                tail=np.arange(reference[-1,0]+.02,reference[-1,0]+6.01,.02)
                reference=np.vstack([reference,np.c_[tail,np.tile(reference[-1,1:],(len(tail),1))]])
                generation.update(nominal_reference_reused=True,ik_iterations=0)
        if reference is None:
            try:
                reference=plan(self.model,actual,goal[:3,3]-t[:3,3],anchor=t[:3,3],
                               motion_seconds=self.a.motion_seconds,goal_rotation=goal[:3,:3],
                               outbound_only=True,diagnostics=generation,**holds)
            except RuntimeError as error:
                if not str(error).startswith('Fixed pose IK failed'):raise
                fixed_ik_failure=str(error)
                from planning.compensation_aware_reference import bounded_reference
                reference,evidence=bounded_reference(self.model,actual,wire,goal,motion_seconds=self.a.motion_seconds,
                                                    endpoint_hint=getattr(self.a,'endpoint_hint',None),**holds)
                evidence['original_reference_failure']=fixed_ik_failure
                save(self.out/'compensation_aware_reference.json',evidence)
                if not getattr(self.a,'check_live_corridor',False):
                    raise RuntimeError('bounded_reference_requires_live_collision_review')
        generation.setdefault('nominal_reference_reused', False)
        # Keep outbound and hold ONLY. The old generator also contains a return.
        reference=reference[reference[:,0] <= 8+self.a.motion_seconds+1e-9]
        save(self.out/'reference_generation.json',generation)
        seed=np.array(wire)-actual
        seeded=reference[:,1:]+seed
        nominal=reference[:,1:]
        nominal_touches_limit=bool(np.any(nominal<=self.model.lower_bounds) or np.any(nominal>=self.model.upper_bounds))
        # A reference already on a joint bound has no correction headroom,
        # even when the initial bias happens to point inward. Reuse the existing
        # bounded solver/reserve instead of waiting for the live loop to stop.
        if nominal_touches_limit or np.any(seeded<self.model.lower_bounds) or np.any(seeded>self.model.upper_bounds):
            from planning.compensation_aware_reference import bounded_reference
            reference,evidence=bounded_reference(self.model,actual,wire,goal,
                                                 motion_seconds=self.a.motion_seconds,endpoint_hint=getattr(self.a,'endpoint_hint',None),**holds)
            seeded=reference[:,1:]+seed
            save(self.out/'compensation_aware_reference.json',evidence)
            # A changed joint path always requires a new live collision review.
            if not getattr(self.a,'check_live_corridor',False):
                raise RuntimeError('bounded_reference_requires_live_collision_review')
        if adaptive:
            from planning.compensation_aware_reference import retime_outbound
            reference,timing=retime_outbound(self.model,reference,self.a.motion_seconds,read(ROOT/'config/pose6d_timing_envelope.json'))
            self.a.motion_seconds=timing['motion_seconds'];seeded=reference[:,1:]+seed
            if np.any(seeded<self.model.lower_bounds) or np.any(seeded>self.model.upper_bounds):raise RuntimeError('retimed_command_joint_bounds')
            save(self.out/'adaptive_timing.json',timing)
        if not np.allclose(reference[0,1:]+seed,wire,atol=1e-12):
            raise RuntimeError('handoff_command_discontinuity')
        if getattr(self.a, 'check_live_corridor', False):
            self.check_live_correction_corridor(reference[:,1:], seeded)
            after_scene=self.planning_scene_signature()
            if self.preparation_scene!=after_scene:
                save(self.out/'scene_change.json',{'before':self.preparation_scene,'after':after_scene})
                raise RuntimeError('scene_changed_during_preparation')
        np.savetxt(self.out/'reference.csv',reference,delimiter=',',header='time_s,q1,q2,q3,q4,q5,q6,q7',comments='')
        config=yaml.safe_load(self.a.config.read_text());p=config['cartesian_position_outer_loop']['ros__parameters']
        p.update(execute=False,reference_csv=str(self.out/'reference.csv'),log=str(self.out/'motion.csv'),
                 expected_initial_actual=actual.tolist(),expected_retained_reference=np.asarray(wire,dtype=float).tolist(),
                 initial_correction_rad=seed.tolist(),initial_filtered_velocity_rad_s=[0.]*7)
        if adaptive:
            p.update(terminal_settle_after_s=self.a.motion_seconds,
                terminal_position_tolerance_mm=self.a.position_tolerance_mm,
                terminal_orientation_tolerance_deg=self.a.orientation_tolerance_deg)
        # Frozen production configuration, no gain or gate changes.
        if p.get('task_space')!='pose6d' or p.get('mode')!='closed' or not p.get('seed_first_command'):
            raise RuntimeError('frozen_pose6d_configuration_required')
        for key in ['freeze_correction_windows','return_gate_s']: p.pop(key,None)
        (self.out/'bound.yaml').write_text(yaml.safe_dump(config))
        save(self.out/'correction_binding.json',{'actual_rad':actual.tolist(),'wire_rad':np.asarray(wire,dtype=float).tolist(),
              'goal_tcp_matrix':goal.tolist(),'first_command_continuity_rad':float(np.max(abs(reference[0,1:]+seed-wire)))})
        self.duration=float(reference[-1,0])
        save(self.out/'preparation_timing.json',{'full_prepare_count':1,'elapsed_s':time.monotonic()-began})
        return {'goal_tcp_matrix':goal.tolist()}

    def check_live_correction_corridor(self, nominal, seeded):
        """Actual-bound correction is reviewed AFTER MoveIt and before publishing."""
        import rclpy
        from rclpy.node import Node
        from moveit_msgs.srv import GetStateValidity
        from sensor_msgs.msg import JointState
        own_context=not rclpy.ok()
        if own_context:rclpy.init()
        n=Node('pose6d_runtime_corridor_check');states=[]
        sub=n.create_subscription(JointState,'/joint_states',states.append,10)
        client=n.create_client(GetStateValidity,'/check_state_validity')
        result={'passed':False,'checked':0,'motion_commands':0,'request_timeout_s':3.,
                'service_discovery_timeout_s':4.,'state_timeout_s':3.,'requests':[]}
        check_began=time.monotonic();discovery_began=check_began
        try:
            available=client.wait_for_service(timeout_sec=4)
            result['service_discovery_s']=time.monotonic()-discovery_began
            if not available:raise RuntimeError('collision_service_missing')
            names=[f'openarm_right_joint{i}' for i in range(1,8)]
            end=time.monotonic()+3
            while (not states or not set(names).issubset(states[-1].name)) and time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.05)
            if not states or not set(names).issubset(states[-1].name):raise RuntimeError('collision_check_complete_right_state_missing')
            from copy import deepcopy
            complete_state=deepcopy(states[-1])
            actual=[complete_state.position[list(complete_state.name).index(name)] for name in names]
            other={name:float(value) for name,value in zip(complete_state.name,complete_state.position) if name not in names}
            sample_only=(getattr(self,'_current_sample_only',False)
                and getattr(self,'_reviewed_other_joint_positions',None)==other)
            vectors=np.asarray(actual)[None,:] if sample_only else physical_reference_samples(nominal,seeded,actual)
            result['other_joint_positions']=other
            result['full_path_rechecked']=not sample_only
            result.update(policy='measured_actual_and_nominal_physical_reference',
                seeded_commands_are_physical_configurations=False,
                command_bounds_checked_separately=True,actual_joint_positions_rad=actual)
            result.update(nominal_sample_count=len(nominal),unique_physical_sample_count=len(vectors),
                          state_header={'sec':complete_state.header.stamp.sec,'nanosec':complete_state.header.stamp.nanosec}
                          if hasattr(complete_state,'header') else None)
            for index,q in enumerate(vectors):
                req=GetStateValidity.Request();req.group_name='right_arm'
                req.robot_state.joint_state=deepcopy(complete_state);req.robot_state.is_diff=True
                positions=list(req.robot_state.joint_state.position)
                for name,value in zip(names,q):positions[list(req.robot_state.joint_state.name).index(name)]=float(value)
                req.robot_state.joint_state.position=positions
                request_began=time.monotonic()
                timing={'sample_index':index,'sent_unix_ns':time.time_ns()}
                result['requests'].append(timing)
                f=client.call_async(req);rclpy.spin_until_future_complete(n,f,timeout_sec=3)
                timing.update(elapsed_s=time.monotonic()-request_began,response_received=f.done() and f.result() is not None)
                if not timing['response_received']:
                    result.update(failure_type='correction_collision_check_timeout',failed_joint_positions_rad=q.tolist(),
                                  collision_result='not_completed_no_collision_verdict')
                    raise RuntimeError('correction_collision_check_timeout')
                result['checked']+=1
                if not f.result().valid:
                    result['contacts']=[(x.contact_body_1,x.contact_body_2) for x in f.result().contacts]
                    result['failed_joint_positions_rad']=q.tolist()
                    result['failed_sample_matches']={label:np.flatnonzero(np.max(abs(values-q),axis=1)<1e-9).tolist()
                        for label,values in (('nominal',nominal),('seeded_command',seeded))}
                    result['path_sample_count']=len(nominal)
                    result['endpoint_matches']={label:bool(indices and len(nominal)-1 in indices)
                        for label,indices in result['failed_sample_matches'].items()}
                    result['interpretation']='Measured-state/nominal-reference collision; modeled contact is not independently measured physical contact.'
                    result['contact_details']=[{'body_1':x.contact_body_1,'body_2':x.contact_body_2,
                        'position':{'x':x.position.x,'y':x.position.y,'z':x.position.z},
                        'normal':{'x':x.normal.x,'y':x.normal.y,'z':x.normal.z},
                        'depth_m':x.depth,'frame_id':x.header.frame_id} for x in f.result().contacts]
                    raise RuntimeError('actual_bound_correction_corridor_collision')
            result['passed']=True
        finally:
            result['elapsed_s']=time.monotonic()-check_began
            save(self.out/'runtime_correction_corridor.json',result);n.destroy_node()
            if own_context:rclpy.shutdown()

    def correct(self):
        failure=None;began=time.monotonic();started_unix_ns=time.time_ns();guard_ready_s=None
        with (self.out/'guard.log').open('w') as f:
            guard=subprocess.Popen([sys.executable,str(ROOT/'scripts/cartesian_outer_passive_guard.py'),'--side','right','--output',str(self.out/'guard')],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
            try:
                deadline=time.monotonic()+5.
                while not (self.out/'guard/ready.json').exists():
                    if guard.poll() is not None or time.monotonic()>=deadline:raise RuntimeError('passive_guard_not_ready')
                    time.sleep(.01)
                guard_ready_s=time.monotonic()-began
                if guard.poll() is not None or (self.out/'guard/critical_events.jsonl').stat().st_size:
                    raise RuntimeError('passive_guard_preflight_failed')
                self.command([self.a.binary,'--ros-args','--params-file',self.out/'bound.yaml','-p','execute:=true'],'pose6d',self.duration+20)
            except Exception as error:
                failure=error
            finally:
                if guard.poll() is None: guard.send_signal(signal.SIGINT);guard.wait(timeout=25)
        guard_result=read(self.out/'guard/outcome.json')
        rows=[]
        if (self.out/'motion.csv').exists():
            with (self.out/'motion.csv').open() as f: rows=list(csv.DictReader(f))
        completed=bool(rows and float(rows[-1]['elapsed_s'])>=self.duration-.1)
        completion=self.out/'motion.csv.completion.json'
        if getattr(self.a,'adaptive_timing',False):
            completed=completion.exists() and read(completion).get('settled') is True
        self.end_ns=time.time_ns()
        # Preserve the last published command, correction and filter state even if
        # admission fails later. Never reset to an old pre-MoveIt state file.
        if rows:
            from execution.runtime_identity import recording_driver
            current_driver = recording_driver(self.a, ROOT/'generated/j4_terminal_test/last_cartesian_state.json')
            maps = Path(f'/proc/{current_driver}/maps').read_text()
            if 'libopenarm_hardware.so' not in maps:
                raise RuntimeError('bound_hardware_driver_missing')
            last=rows[-1];vec=lambda k:[float(last[f'{k}{j}']) for j in range(1,8)]
            save(self.out/'cartesian_retained_state.json',{'driver_pid':current_driver,'owner':'cartesian',
                 'nominal_q':vec('q_ref'),'correction_q':vec('correction'),
                 'filtered_velocity_q':vec('dq_filtered'),'published_q':vec('q_published'),
                 'source':str(self.out),'completed':completed,'guard_fault':guard_result['fault']})
            # Fresh wire capture binds the exact retained codes, never float-to-code guesses.
            if completed and guard_result['fault'] is None:
                from run_right_pose6d_steps import capture
                _,wire=capture(self.out/'final_receiver',vec('q_published'))
                state=read(self.out/'cartesian_retained_state.json');state['wire_q']=np.asarray(wire,dtype=float).tolist()
                state['independent_final_hold_checked']=True
                state['deadband_mm']=yaml.safe_load(self.a.config.read_text())['cartesian_position_outer_loop']['ros__parameters']['deadband_mm']
                destination=ROOT/'generated/j4_terminal_test/last_cartesian_state.json'
                if destination.exists(): (self.out/'prior_cartesian_state_ARCHIVE.json').write_bytes(destination.read_bytes())
                save(destination,state)
        from j4_terminal_test import position_codes
        binding=read(self.out/'correction_binding.json')
        first_motion=next((row for row in rows if not np.array_equal(
            position_codes([float(row[f'q_published{j}']) for j in range(1,8)]),position_codes(binding['wire_rad']))),None)
        reuse=self.out/'preparation_reuse.json'
        timing={'started_unix_ns':started_unix_ns,'finished_unix_ns':time.time_ns(),
            'correct_elapsed_s':time.monotonic()-began,'guard_ready_s':guard_ready_s,
            'first_motion_command_wall_ns':int(first_motion['wall_ns']) if first_motion else None,
            'last_command_wall_ns':int(rows[-1]['wall_ns']) if rows else None,
            'reference_window_s':self.duration,'motion_seconds':self.a.motion_seconds,
            'terminal_settle':read(completion) if completion.exists() else None,
            'execution_full_prepare_count':0 if reuse.exists() and read(reuse).get('reused') else 1}
        prior=getattr(self.a,'prior_stage_completed_unix_ns',None)
        timing['prior_stage_completed_unix_ns']=prior
        timing['prior_receipt_to_first_command_s']=(int(first_motion['wall_ns'])-prior)/1e9 if first_motion and prior else None
        save(self.out/'execution_timing.json',timing)
        if failure is not None:
            diagnostic=self.out/'motion.csv.failure.json'
            if diagnostic.exists():
                detail=read(diagnostic);save(self.out/'controller_failure.json',detail)
                raise RuntimeError(detail.get('failure_type','controller_stopped')+': '+detail.get('error',str(failure)))
            raise failure
        return {'completed':completed,'guard_fault':guard_result['fault'],'timing':timing}

    def observe(self):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            d=self.snapshot('after_correction')
            d['fresh_after_correction']=(self.end_ns is not None and d['image']['received_unix_ns']>self.end_ns
                                          and d['joint_state']['stamp_ns']>self.end_ns)
            if d['fresh_after_correction']: return d
            time.sleep(.05)
        raise RuntimeError('post_correction_observation_not_fresh')

    def assess(self,goal,observed):
        from scipy.spatial.transform import Rotation
        actual=self.model.forward(observed['joint_state']['position'])
        mm=float(np.linalg.norm(goal[:3,3]-actual[:3,3])*1000)
        deg=float(np.degrees(Rotation.from_matrix(actual[:3,:3].T@goal[:3,:3]).magnitude()))
        return {'position_error_mm':mm,'orientation_error_deg':deg,
                'arrived':mm<=self.a.position_tolerance_mm and deg<=self.a.orientation_tolerance_deg,
                'evidence':'actual joint-feedback FK; not independent physical TCP metrology'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['plan','goal','review','output']: p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--goal-key',default='pregrasp')
    p.add_argument('--driver-pid',type=int,help='Current verified session driver identity for result metadata; no control-policy change')
    p.add_argument('--execute',action='store_true')
    p.add_argument('--adaptive-timing',action='store_true',help='Production outbound retiming and stable-endpoint completion; legacy experiments stay opt-in')
    p.add_argument('--bridge',default='http://127.0.0.1:18765')
    p.add_argument('--motion-seconds',type=int,default=8)
    p.add_argument('--position-tolerance-mm',type=float,default=3.)
    p.add_argument('--orientation-tolerance-deg',type=float,default=1.)
    p.add_argument('--config',type=Path,default=ROOT/'config/moveit_pose6d_frozen.yaml')
    p.add_argument('--binary',type=Path,default=ROOT/'generated/pose6d_runtime/build/cartesian_outer_loop')
    a=p.parse_args();a.check_live_corridor=True;goal,review=validate_files(a)
    if a.motion_seconds<=0 or a.position_tolerance_mm<=0 or a.orientation_tolerance_deg<=0: p.error('positive durations and task acceptance tolerances required')
    if not a.execute: print(json.dumps({'file_validation_pass':True,'hardware_calls':0}));return
    result=run_chain(HardwareHooks(a,goal),goal,a.output,review['request_id'],registry=ROOT/'logs/moveit_pose6d_request_claims')
    print(json.dumps(result,indent=2));sys.exit(0 if result['success'] else 1)
if __name__=='__main__':main()

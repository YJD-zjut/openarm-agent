"""Plan-only ROS2 MoveIt port for complete skill bundles.

Never executes trajectories, changes controllers, sets ACM entries or sends CAN.
All planning settings are caller-supplied; no new live defaults are activated.
Actual control delegates to the already verified executor and frozen 6D loop.
"""
from copy import deepcopy
import hashlib,json,time
from pathlib import Path
from uuid import uuid4
import numpy as np
from planning.compensation_aware_reference import bounded_reference, MOVEIT_ANGLE_RAD
from scene.manager import pose
from scene.ros_backend import ros_fields


class MoveItPlanningPort:
    def __init__(self,node,model,directory,settings):
        self.node,self.model,self.directory,self.settings=node,model,Path(directory),dict(settings)
        self.directory.mkdir(parents=True,exist_ok=True)
        self._validity_client=None;self._move_client=None
        self.search_deadline=None
        needed=('motion_seconds','opening_target_m','opening_samples','joint_goal_tolerance_rad',
                'allowed_planning_time_s','planning_attempts','velocity_scaling','acceleration_scaling',
                'collision_sample_spacing_rad','service_timeout_s','planning_timeout_s',
                'opening_duration_s','opening_steps')
        if any(k not in settings for k in needed):raise ValueError('explicit_planning_settings_required')

    def _remaining_timeout(self,seconds):
        deadline=getattr(self,'search_deadline',None)
        if deadline is None:return seconds
        remaining=deadline-time.monotonic()
        if remaining<=0:raise TimeoutError('search_budget_exhausted')
        return min(seconds,remaining)

    def _wait(self,f,timeout,*,cancel_future=True):
        import rclpy
        deadline=getattr(self,'search_deadline',None)
        if deadline is not None:
            if time.monotonic()>=deadline:raise TimeoutError('search_budget_exhausted')
            timeout=min(timeout,deadline-time.monotonic())
        rclpy.spin_until_future_complete(self.node,f,timeout_sec=timeout)
        if not f.done() or f.result() is None:
            if cancel_future:f.cancel()
            if deadline is not None and time.monotonic()>=deadline:raise TimeoutError('search_budget_exhausted')
            raise RuntimeError('planning_response_missing')
        return f.result()

    def _request_plan_cancellation(self,handle):
        self.planning_request_unconfirmed=True
        self.planning_cancellation={'requested':False,'server_termination_confirmed':False}
        try:
            cancellation=handle.cancel_goal_async()
            self.planning_cancellation['requested']=True
            self.planning_cancellation['response_received']=cancellation.done()
        except Exception as error:
            self.planning_cancellation['error']=str(error)

    def _planning_result(self,handle):
        future=handle.get_result_async()
        try:
            return self._wait(future,self.settings['planning_timeout_s'],cancel_future=False).result
        except (RuntimeError,TimeoutError):
            self._request_plan_cancellation(handle)
            raise

    def _state(self,state):
        from sensor_msgs.msg import JointState
        from rosidl_runtime_py.set_message import set_message_fields
        msg=JointState();set_message_fields(msg,state['robot']['full_joint_state']);return msg

    def _q(self,state):
        msg=self._state(state);names=list(self.model.joint_names)
        q=np.array([msg.position[list(msg.name).index(n)] for n in names])
        wire=np.array(state['robot']['wire_q'],float)
        return msg,q,wire

    def _valid(self,positions,msg):
        from moveit_msgs.srv import GetStateValidity
        if self._validity_client is None:self._validity_client=self.node.create_client(GetStateValidity,'/check_state_validity')
        c=self._validity_client
        if not c.wait_for_service(timeout_sec=self._remaining_timeout(self.settings['service_timeout_s'])):raise RuntimeError('collision_service_missing')
        req=GetStateValidity.Request();req.group_name='right_arm';req.robot_state.is_diff=True;req.robot_state.joint_state=deepcopy(msg)
        q=list(msg.position)
        for name,value in zip(self.model.joint_names,positions):q[list(msg.name).index(name)]=float(value)
        req.robot_state.joint_state.position=q;r=self._wait(c.call_async(req),self.settings['service_timeout_s'])
        return {'valid':r.valid,'contacts':[[x.contact_body_1,x.contact_body_2] for x in r.contacts]}

    def _check_path(self,points,msg):
        checked=0
        for a,b in zip(points[:-1],points[1:]):
            a=np.array(a);b=np.array(b);ticks=max(1,int(np.ceil(np.max(abs(b-a))/self.settings['collision_sample_spacing_rad'])))
            for u in np.linspace(0,1,ticks+1):
                r=self._valid(a+(b-a)*u,msg);checked+=1
                if not r['valid']:return {'status':'failed','checked':checked,'error':'path_collision','evidence':r}
        return {'status':'succeeded','checked':checked}

    def _solve(self,actual,wire,goal):
        _,e=bounded_reference(self.model,actual,wire,np.array(goal),motion_seconds=self.settings['motion_seconds'],moveit_endpoint=True,
                              **({'deadline':self.search_deadline} if getattr(self,'search_deadline',None) else {}))
        return self._validated_endpoint(e,goal)

    def _validated_endpoint(self,evidence,goal):
        target=evidence['endpoint_nominal_rad']
        # Match the existing executor admission before generating/claiming a
        # bundle. The geometry solver's looser convergence is not admission.
        from scipy.spatial.transform import Rotation
        endpoint=self.model.forward(target);goal=np.asarray(goal)
        distance = float(np.linalg.norm(endpoint[:3,3] - goal[:3,3]))
        angle = float(Rotation.from_matrix(endpoint[:3,:3].T @ goal[:3,:3]).magnitude())
        valid = distance <= .00011 and angle <= MOVEIT_ANGLE_RAD
        attempts = evidence.get('solver_attempts', [])
        if not valid or any('refinement' in row for row in attempts):
            path = self.directory / ('endpoint_' + uuid4().hex + '.json')
            path.write_text(json.dumps(dict(position_mm=distance*1000, angle_rad=angle,
                                            accepted=valid, attempts=attempts), indent=2))
        if not valid:
            raise ValueError('moveit_and_pose6d_goal_mismatch')
        return target

    def _solve_final_approach(self,pregrasp,goal):
        reference,evidence=bounded_reference(self.model,pregrasp,pregrasp,np.asarray(goal),
                                             motion_seconds=self.settings['motion_seconds'],moveit_endpoint=True,
                              **({'deadline':self.search_deadline} if getattr(self,'search_deadline',None) else {}))
        self._validated_endpoint(evidence,goal)
        return reference

    def _plan(self,msg,wire,target):
        from rclpy.action import ActionClient
        from moveit_msgs.action import MoveGroup
        from moveit_msgs.msg import Constraints,JointConstraint
        g=MoveGroup.Goal();g.planning_options.plan_only=True;r=g.request;r.group_name='right_arm'
        r.start_state.is_diff=True;r.start_state.joint_state=deepcopy(msg);positions=list(msg.position)
        for n,q in zip(self.model.joint_names,wire):positions[list(msg.name).index(n)]=float(q)
        r.start_state.joint_state.position=positions;r.allowed_planning_time=self._remaining_timeout(self.settings['allowed_planning_time_s']);r.num_planning_attempts=self.settings['planning_attempts']
        r.max_velocity_scaling_factor=self.settings['velocity_scaling'];r.max_acceleration_scaling_factor=self.settings['acceleration_scaling']
        con=Constraints();tol=self.settings['joint_goal_tolerance_rad']
        for n,q in zip(self.model.joint_names,target):con.joint_constraints.append(JointConstraint(joint_name=n,position=float(q),tolerance_above=tol,tolerance_below=tol,weight=1.))
        r.goal_constraints=[con]
        if self._move_client is None:self._move_client=ActionClient(self.node,MoveGroup,'/move_action')
        client=self._move_client
        if not client.wait_for_server(timeout_sec=self._remaining_timeout(self.settings['service_timeout_s'])):raise RuntimeError('moveit_unavailable')
        self.planning_request_unconfirmed=False
        submitted=client.send_goal_async(g)
        try:
            handle=self._wait(submitted,self.settings['service_timeout_s'],cancel_future=False)
        except (RuntimeError,TimeoutError):
            self.planning_request_unconfirmed=True
            self.planning_cancellation={'requested':False,'cancel_on_acceptance':True,'server_termination_confirmed':False}
            def cancel_late_acceptance(future):
                if not future.cancelled() and future.result() is not None and future.result().accepted:
                    self._request_plan_cancellation(future.result())
            submitted.add_done_callback(cancel_late_acceptance)
            raise
        if not handle.accepted:raise RuntimeError('planning_rejected')
        result=self._planning_result(handle)
        if result.error_code.val!=1:return {'status':'failed','error':'moveit_plan_failed','error_code':result.error_code.val}
        jt=result.planned_trajectory.joint_trajectory
        if list(jt.joint_names)!=list(self.model.joint_names) or len(jt.points)<2:raise ValueError(f'unexpected_planned_trajectory:names={list(jt.joint_names)},points={len(jt.points)}')
        return {'status':'succeeded','plan':{'planning_only':True,'error_code':1,'joint_names':list(jt.joint_names),
            'points':[{'positions':list(p.positions),'velocities':list(p.velocities),'accelerations':list(p.accelerations),
                       'time_from_start_s':p.time_from_start.sec+p.time_from_start.nanosec*1e-9} for p in jt.points]}}

    def _artifact(self,plan,goal,source_revision,actual):
        out=self.directory/uuid4().hex;out.mkdir()
        plan={**plan,'command_continuity':{'actual_start':list(map(float,actual))},'target_revision':source_revision}
        (out/'plan.json').write_text(json.dumps(plan,indent=2));(out/'goal.json').write_text(json.dumps({'key_tcp_poses':{'target':goal}},indent=2))
        # Authorization is bound to the actual Agent request by the actuator adapter.
        review={'plan_sha256':hashlib.sha256((out/'plan.json').read_bytes()).hexdigest(),
            'goal_sha256':hashlib.sha256((out/'goal.json').read_bytes()).hexdigest(),'goal_key':'target',
            'target_revision':source_revision,'correction_corridor_policy':'check_actual_bound_after_moveit_before_motion',
            'correction_corridor_reviewed':False,'trajectory_and_correction_authorized':False}
        (out/'review.json').write_text(json.dumps(review,indent=2))
        return {'plan':str(out/'plan.json'),'goal':str(out/'goal.json'),'review':str(out/'review.json'),
                'goal_key':'target','motion_seconds':self.settings['motion_seconds']}

    def _prepare_pose(self,state,goal,source_revision):
        msg,actual,wire=self._q(state);target=self._solve(actual,wire,goal);result=self._plan(msg,wire,target)
        # MoveIt may return a path invalidated by postprocessing or by our
        # original denser check. Search again, never weaken that check.
        attempts=[]
        for attempt in range(1,6):
            if attempt>1:result=self._plan(msg,wire,target)
            check=(self._check_path([p['positions'] for p in result['plan']['points']],msg)
                   if result['status']=='succeeded' else result)
            row={'attempt':attempt,'planning':result,'validation':check}
            self.directory.mkdir(parents=True,exist_ok=True)
            path=self.directory/('pose_attempt_'+uuid4().hex+'.json')
            path.write_text(json.dumps(row,indent=2))
            attempts.append({'attempt':attempt,'status':check['status'],
                'error':check.get('error'),'error_code':check.get('error_code'),
                'evidence':check.get('evidence'),'artifact':str(path)})
            if check['status']=='succeeded':
                return {'status':'succeeded','bundle':self._artifact(result['plan'],goal,source_revision,actual),
                        'evidence':{**check,'planning_attempts':attempts}}
            retry=(check.get('error')=='path_collision' or
                   check.get('error')=='moveit_plan_failed' and check.get('error_code') in (-1,-2,-6))
            if not retry:break
            # A colliding endpoint is not a sampling failure. No blind retries.
            for label,q in (('start',wire),('goal',target)):
                valid=self._valid(q,msg)
                if not valid['valid']:
                    return {'status':'failed','error':label+'_collision','evidence':valid,'planning_attempts':attempts}
        return {**check,'planning_attempts':attempts}

    def check_opening_sweep(self,state):
        return self.check_gripper_sweep(state,self.settings['opening_target_m'])

    def check_gripper_sweep(self,state,target_position):
        """Reuse the same measured two-finger sweep, including existing ACM.

        No target-object exemption is created for a generic close.
        """
        if not np.isfinite(target_position) or not 0<=target_position<=.044:
            raise ValueError('gripper_target_outside_existing_slide_range')
        msg,actual,_=self._q(state)
        s=self.settings
        fingers=[n for n in msg.name if n.startswith('openarm_right_finger_joint')]
        if not fingers:return {'status':'failed','error':'measured_finger_state_missing'}
        for u in np.linspace(0,1,s['opening_samples']):
            test=deepcopy(msg);p=list(msg.position)
            for name in fingers:
                j=list(msg.name).index(name);p[j]=(1-u)*msg.position[j]+u*target_position
            test.position=p;r=self._valid(actual,test)
            if not r['valid']:return {'status':'failed','error':'opening_sweep_collision' if target_position==s['opening_target_m'] else 'closing_sweep_collision','evidence':r}
        return {'status':'succeeded'}

    def prepare_grasp_candidate(self,state,candidate,index):
        try:
            msg,actual,wire=self._q(state);opened=deepcopy(msg);positions=list(msg.position);s=self.settings
            fingers=[n for n in msg.name if n.startswith('openarm_right_finger_joint')]
            if not fingers:return {'status':'failed','error':'measured_finger_state_missing'}
            # Existing pure endpoint solves first: reject unreachable geometry
            # before repeating opening-sweep validity services. No motion.
            goals=candidate['key_tcp_poses'];pre=self._solve(actual,wire,goals['pregrasp'])
            reference=self._solve_final_approach(pre,goals['grasp'])
            sweep=self.check_opening_sweep(state)
            if sweep['status']!='succeeded':return sweep
            for name in fingers:positions[list(msg.name).index(name)]=s['opening_target_m']
            opened.position=positions
            plan=self._plan(opened,wire,pre)
            if plan['status']!='succeeded':return plan
            check=self._check_path([p['positions'] for p in plan['plan']['points']],opened)
            if check['status']!='succeeded':return check
            # Final actual-bound correction is rebuilt by the existing executor.
            # Preview the same object/robot trajectory now, including measured bias.
            final=self._check_path(reference[:,1:].tolist(),opened)
            if final['status']!='succeeded':return final
            source=state['observation']['revision'];artifact=self._artifact(plan['plan'],goals['pregrasp'],source,actual)
            artifact['adaptive_timing']=True
            final_path=Path(artifact['plan']).parent/'nominal_final_approach.csv'
            np.savetxt(final_path,reference,delimiter=',')
            bundle={'candidate_id':str(index),'ranking_cost':float(np.linalg.norm(np.array(pre)-actual)),
                'requires_open':any(msg.position[list(msg.name).index(n)]!=s['opening_target_m'] for n in fingers),
                'open':{'target_position':s['opening_target_m'],'duration':s['opening_duration_s'],'steps':s['opening_steps']},
                'pregrasp':artifact,'final_approach':{'goal':goals['grasp'],'motion_seconds':s['motion_seconds']},
                'nominal_grasp_endpoint_rad':reference[-1,1:].tolist(),
                'nominal_final_approach_reference':str(final_path),
                'source_revision':source,'planning_fingers_are_explicit_hypothesis':True,
                'evidence':{'pregrasp_path':check,'final_approach':final},'close':{}}
            return {'status':'succeeded','bundle':bundle}
        except Exception as exc:
            failure={'status':'failed','error':str(exc)}
            if getattr(self,'planning_request_unconfirmed',False):
                failure.update(planning_request_unconfirmed=True,planning_cancellation=self.planning_cancellation)
            if hasattr(exc,'solver_attempts'):
                failure['solver_attempts']=exc.solver_attempts
            return failure

    def validate_grasp(self,bundle,state):
        try:
            files=bundle['pregrasp'];review=json.loads(Path(files['review']).read_text())
            if (hashlib.sha256(Path(files['plan']).read_bytes()).hexdigest()!=review['plan_sha256']
                    or hashlib.sha256(Path(files['goal']).read_bytes()).hexdigest()!=review['goal_sha256']):
                return {'status':'failed','error':'prepared_artifact_hash_mismatch'}
            for key in ('requires_open','open','final_approach','source_revision','candidate_id'):bundle[key]
            return {'status':'succeeded','evidence':{'prepared_candidate':bundle['candidate_id']}}
        except (KeyError,ValueError,OSError) as exc:
            return {'status':'failed','error':'prepared_bundle_invalid:'+str(exc)}

    def revalidate_motion(self,bundle,state):
        msg,_,_=self._q(state);plan=json.loads(Path(bundle['plan']).read_text())
        return self._check_path([p['positions'] for p in plan['points']],msg)

    def motion_start_matches(self,bundle,state):
        from execute_moveit_then_pose6d import TRAJECTORY_START_TOLERANCE_RAD
        _,actual,wire=self._q(state)
        plan=json.loads(Path(bundle['plan']).read_text())
        first=np.asarray(plan['points'][0]['positions'])
        start=np.asarray(plan.get('command_continuity',{}).get('actual_start',first))
        from j4_terminal_test import position_codes
        return (np.max(abs(actual-start))<TRAJECTORY_START_TOLERANCE_RAD
                and np.array_equal(position_codes(wire),position_codes(first)))

    def refresh_motion_start(self,bundle,state):
        """Replan the same goal from measured post-opening actual/held state."""
        from scene.manager import transform
        goal=json.loads(Path(bundle['goal']).read_text())['key_tcp_poses'][bundle.get('goal_key','target')]
        revision=json.loads(Path(bundle['plan']).read_text())['target_revision']
        return self._prepare_pose(state,transform(goal),revision)

    def prepare_transport(self,state,preview):
        return self._prepare_pose(state,preview['preplace_base_tcp'],preview['revision'])

    def prepare_place(self,state,preview):
        result=self._prepare_pose(state,preview['base_tcp'],preview['revision'])
        if result['status']!='succeeded':return result
        return {'status':'succeeded','bundle':{'placement':result['bundle'],
            'release':{'target_position':self.settings['opening_target_m'],
                       'duration':self.settings['opening_duration_s'],'steps':self.settings['opening_steps']},
            'geometry':preview},'evidence':result.get('evidence')}

    def validate_place(self,bundle,state):return {'status':'succeeded','evidence':{'prepared_place':bundle['placement']['goal']}}

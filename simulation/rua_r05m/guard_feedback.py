"""Opt-in software execution-state feedback, never physical success truth."""
from agent import spec
from rua_r05m.evidence import EvidenceView
from plan import PADS, fk
from backend import target
from rua_perception.embodied import base_effect


def planning_scope(sim):
    """Report the existing planner's assumptions, not a measured load verdict."""
    return dict(
        run_id=sim.run.name,sim_s=float(sim.d.time),operation_number=len(sim.ops),
        source='Current native Planner configuration used by this query',
        collision_geometry='Existing compiled simulation collision model; not a complete observed-world reconstruction',
        rigid_registered_payload_included=sim.planner.payload is not None,
        registered_payload_assumption='Stored rigid TCP-to-payload transform on scratch data; no slip or deformation prediction',
        support_contact_mode=bool(sim.planner.support),
        physical_carrying=None,observed_payload_geometry_complete=None,
        dispatch_authorization=None,
        scope='Path feasibility within this model only. No payload registration does not prove an empty hand. '
              'Registration does not prove current grip, identity, actual attachment or safe physical motion. '
              'The requested path does not cover an unrequested later action; dispatch retains all original checks.')


def execution_state(sim):
    sid=sim.snap
    fresh=None
    if sid is not None:
        try:
            sim.current(sid)
            fresh=True
        except ValueError:
            fresh=False
    # This is the same current contact set used by the original guarded
    # placement predicate. Expose pad booleans only, never private owner IDs.
    pad_contacts=sim.touch() & PADS if sim.planner.allowed is not None else set()
    both_pads=PADS <= pad_contacts
    body=sim.get_robot_state()
    if (body['run_id']!=sim.run.name or body['sim_time']!=float(sim.d.time)
            or body['operation_number']!=len(sim.ops)):
        raise ValueError('execution measurement identity mismatch')
    return dict(
        run_id=sim.run.name,sim_s=float(sim.d.time),operation_number=len(sim.ops),
        source='current native execution guard software; read only',
        guard=dict(locked=bool(sim.locked),
                   contact_binding_registered=sim.planner.allowed is not None,
                   collision_payload_registered=sim.planner.payload is not None,
                   payload_support_contact_permitted=bool(sim.planner.support)),
        observation=dict(snapshot_id=sid,fresh=fresh),
        body_measurement=dict(
            run_id=body['run_id'],sim_s=body['sim_time'],
            operation_number=body['operation_number'],
            joint_state=body['joint_state'],tcp_pose=body['tcp_pose'],
            source='Current existing encoder-FK state read; not an external pose measurement or carrying verdict.'),
        current_placement_gate=dict(
            snapshot_present=sid is not None,
            collision_payload_registered=sim.planner.payload is not None,
            both_pad_contacts_with_registered_binding=both_pads,
            native_precondition_conjunction=bool(sid is not None and sim.planner.payload is not None and both_pads),
            source='Current original backend.place predicate inputs; after-call state, not reconstructed pre-rejection state.',
            scope='Necessary software/contact predicate only. Does not establish object identity, carrying, complete feasibility, orientation, permission to dispatch or physical success.'),
        physical_effect=dict(carrying=None,object_identity=None,task_complete=None),
        dispatch_authorization=None,executed=False,new_capture=False,
        meaning='Software registration is distinct from measured contact, actual carrying and task completion. This query grants no action permission; each action retains its original checks.')


class GuardFeedback(EvidenceView):
    # Explicitly scoped to existing observation-only queries. Writes and
    # unclassified tools keep the original outer unknown/error handling.
    observation_errors=frozenset({'measure_grasp_axes','sample_evidence','segment','inspect_scene'})
    def setup(self):
        cfg,api,prompt,budget=super().setup()
        api.append(spec('execution_state','只读查询当前执行守护的软件登记与快照时效；不证明实际持物或任务成功，不授予动作权限。',{},[]))
        return cfg,api,prompt,budget

    def call(self,sim,name,args,events):
        if name=='execution_state':
            if args:return dict(error='unexpected argument',dispatched=False)
            return execution_state(sim)
        try:
            result=super().call(sim,name,args,events)
        except ValueError as exc:
            if name not in self.observation_errors | {'check_motion'} or name in self.writes:
                raise
            # Preserve the original outer-handler error spelling/truncation.
            # Do not assert not_started: this observation handler was entered.
            result=dict(error=str(exc)[:220])
        if name=='check_motion' and isinstance(result,dict):
            result=dict(result,collision_scope=planning_scope(sim))
            if result.get('error'):
                # These are the original local solver/path-check outcomes,
                # not a certificate of global physical impossibility. Keep
                # the outer-handler's original error spelling and result.
                error=result['error']
                stage={'ik_unreachable':'local_ik_search',
                       'planned collision':'model_path_collision_check'}.get(error,'unclassified_query_rejection')
                result=dict(result,query_failure_scope=dict(
                    stage=stage,global_physical_feasibility=None,
                    collision_path_checked=False if error=='ik_unreachable' else
                        (True if error=='planned collision' else None),
                    dispatch_authorization=None,
                    meaning='Rejected query in the existing local planner/validator. '
                            'No physical action was dispatched by this query; '
                            'the original rejection and all dispatch checks remain. '
                            'Failure is not proof that every alternative motion or task is impossible.'))
                # Native solve reached a validated relative target. The serial
                # query leaves encoder state unchanged, even on rejection.
                if (error in ('ik_unreachable','planned collision') and
                        args.get('action')=='move_relative'):
                    start=fk(sim.d)
                    result['query_failure_scope']['request_geometry']=dict(
                        source='Current encoder FK at query, not the supplied image pose',
                        tcp_base_m=start[:3,3].tolist(),
                        nominal_base=base_effect(start,target(start,args)),
                        executed=False)
        # Add factual state alongside native feedback, preserving every original
        # field/check. Native action `error` may be a numerical endpoint residual,
        # not a failure verdict; neither this attachment nor truthiness grades it.
        if name!='check_motion' and isinstance(result,dict) and (result.get('error') or result.get('status') in ('stopped','not_started')):
            result=dict(result,execution_guard_state=execution_state(sim))
        return result

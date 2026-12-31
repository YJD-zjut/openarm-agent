"""Opt-in joint routes for an actor's requested TCP endpoint. Never alters relative moves."""
import json
from time import monotonic_ns
import numpy as np
from agent import spec
from backend import target, put, uid
from plan import Planner, fk
from .upstream import Chain, connect


def search(s, goal):
    """Direct first. Try original joint branch before proposing alternative endpoints."""
    q0 = s.d.qpos[9:16].copy()
    p = Planner(s.m)
    p.payload, p.allowed = s.planner.payload, s.planner.allowed
    p.support, p.clearance = s.planner.support, s.planner.clearance
    initial = p.ik(goal,q0)
    checks = []
    def attempt(q, source):
        invalid = p.check(s.d,[q0,q])
        if invalid:
            path = connect(p,s.d,q0,q)
        else:
            path = dict(status='direct',path=[q0.tolist(),q.tolist()])
        checks.append(dict(source=source, **path))
        return path['path']
    if initial is not None:
        path = attempt(initial,'original')
        if path:
            return path, checks
    solutions = Chain(s.m).solutions(goal,q0)
    for v in solutions:
        q = np.asarray(v['q'])
        if initial is not None and np.allclose(q,initial,atol=1e-8,rtol=0):
            continue
        path = attempt(q,'kdl_seed_'+str(v['seed']))
        if path:
            return path, checks
    return None, checks


def preview(s,snapshot_id,frame,translation_m,rotation_vector_rad):
    s.current(snapshot_id)
    if s.locked:
        raise ValueError('halted')
    if (frame not in ('base','tcp') or not all(
            isinstance(x,list) and len(x)==3 and
            all(type(v) in (int,float) and np.isfinite(v) for v in x)
            for x in (translation_m,rotation_vector_rad))):
        raise ValueError('invalid_endpoint')
    # Preserve the same independent pose authorisation as execute_pose and
    # the movement bounds of move_relative. No contact or gripper action.
    command = dict(frame=frame,translation_m=translation_m,rotation_vector_rad=rotation_vector_rad)
    from backend import SCHEMA
    from jsonschema import validate
    for key, value in command.items():
        validate(value, SCHEMA['properties'][key])
    start = fk(s.d)
    goal = target(start, command)
    begin = monotonic_ns()
    path, checks = search(s,goal)
    s.current(snapshot_id)
    result = dict(snapshot_id=snapshot_id, operation_number=len(s.ops),
                  request=command,goal_tcp_base_m=goal.tolist(),
                  nominal_base_translation_m=(goal[:3,3]-start[:3,3]).tolist(),
                  checks=len(checks), route_found=bool(path), executed=False,
                  semantics='Joint route to this endpoint. Path may curve. No grasp, release or load verification. No global reachability verdict.')
    key = uid()
    if path:
        # Bound.dispatch checks snapshot, type, operation, gripper and
        # permission. Sim.dispatch consumes this exact plan once.
        s.plans[key] = snapshot_id,len(s.ops),np.array(path[-1]),goal.copy()
        s.__dict__.setdefault('joint_routes',{})[key] = np.asarray(path)
        result.update(plan_id=key,path_rad=path,solver=checks[-1]['source'],
                      trajectory=checks[-1]['status'])
    put(s.run/f'route-{key}.json',dict(begin_ns=begin,end_ns=monotonic_ns(),
                                       run=s.run.name,result=result,trials=checks))
    return result


class Routed:
    _route = None

    def dispatch(self, tool, **args):
        route = None
        if tool=='execute_pose':
            route = getattr(self,'joint_routes',{}).get(args.get('plan_id'))
        if route is not None:
            try:
                self.current(args.get('snapshot_id'))
            except ValueError as exc:
                return dict(dispatched=False,error=str(exc))
            if not np.array_equal(route[0],self.d.qpos[9:16]):
                return dict(dispatched=False,error='route_origin_changed')
        self._route=route
        try:
            return super().dispatch(tool,**args)
        finally:
            self._route=None
            if hasattr(self,'joint_routes'):
                self.joint_routes={k:v for k,v in self.joint_routes.items() if k in self.plans}

    def move(self,q,f,label):
        path=self._route
        if path is not None and label=='absolute':
            if not np.array_equal(path[-1],q) or self.planner.check(self.d,path):
                raise ValueError('route_recheck_failed')
            for via in path[1:-1]:
                if self.locked:
                    raise ValueError('halted')
                super().move(via.copy(), f, 'carry_detour')
        return super().move(q,f,label)


class RouteAPI:
    def setup(self):
        cfg,api,task,limit=super().setup()
        from backend import SCHEMA
        api.append(spec('plan_tcp_route',
            '只读。以当前手位和 Base 或 TCP 相对平移米、旋转向量弧度指定末端终点，允许关节空间绕行。'
            '返回实际试算途经点及可由 execute_pose 使用的 plan_id。绕行不保证直线、夹持、支撑或许可，不改变夹爪。',
            dict(snapshot_id=dict(type='string'),**{
                k:SCHEMA['properties'][k] for k in ('frame','translation_m','rotation_vector_rad')}),
            ['snapshot_id','frame','translation_m','rotation_vector_rad']))
        return cfg,api,task,limit

    def call(self,sim,name,args,events):
        if name=='plan_tcp_route':
            try:
                return preview(sim,**args)
            except ValueError as e:
                return dict(error=str(e),executed=False)
        return super().call(sim,name,args,events)

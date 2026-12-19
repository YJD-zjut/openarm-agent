"""G isolated Panda action resolution. No object, evaluator or trajectory hints."""
from copy import deepcopy
from scipy.spatial.transform import Rotation
import numpy as np
from r01_api import resolve,pose,vec
from r02_motion_criteria import criteria
from r02_s_session import SCHEMA
from r03re_probe import Uncapped

def unit(x):
    a=vec(x,3)
    n=np.linalg.norm(a)
    if not np.isfinite(n) or not n:raise ValueError('invalid direction')
    return a/n

def orientation(a,current):
    keys=set(a)
    if keys=={'quat_xyzw'}:return pose(a['quat_xyzw'])
    if keys=={'rotation_vector_rad','rotation_frame'}:
        delta=Rotation.from_rotvec(vec(a['rotation_vector_rad'],3))
        if a['rotation_frame']=='world':return delta*current
        if a['rotation_frame']=='tcp':return current*delta
    if keys=={'approach_world','closing_world'}:
        z=unit(a['approach_world'])
        y=unit(a['closing_world'])
        if abs(z@y)>1e-6:raise ValueError('nonorthogonal axes')
        return Rotation.from_matrix(np.column_stack((np.cross(y,z),y,z)))
    if keys in ({'approach_world'},{'closing_world'}):
        k=next(iter(keys))
        src=current.as_matrix()[:,2 if k=='approach_world' else 1]
        dst=unit(a[k])
        if np.allclose(src,-dst,atol=1e-12,rtol=0):raise ValueError('ambiguous half turn: specify second axis')
        return Rotation.align_vectors(dst[None],src[None])[0]*current
    raise ValueError('specify exactly one orientation form')

def resolve_pose(args,state,snapshot):
    a=dict(args)
    rot=a.pop('orientation')
    if type(rot)!=dict or 'yaw_world_rad' in a:raise ValueError('orientation conflict')
    a['yaw_world_rad']=0.
    target=resolve(a,state,snapshot)
    target['quat']=orientation(rot,pose(state['quat'])).as_quat().tolist()
    return target

class Extended(Uncapped):
    g_program=True
    @property
    def model_tools(self):
        tools=deepcopy(super().model_tools)
        for item in tools:
            f=item['function']
            p=f['parameters']
            if f['name'] in ('move','preview_move'):
                p['required']=['frame','xyz_m']
                vector=dict(type='array',items=dict(type='number'),minItems=3,maxItems=3)
                p['properties']['orientation']=dict(type='object',additionalProperties=False,
                    properties=dict(quat_xyzw=dict(vector,minItems=4,maxItems=4),approach_world=vector,
                    closing_world=vector,rotation_vector_rad=vector,rotation_frame=dict(type='string',enum=['world','tcp'])))
                f['description']=f['description'].replace('Requires 54 remaining steps.','').replace('Top-down.','Yaw mode is top-down.')
                f['description']+=' Choose yaw_world_rad OR orientation: absolute unit quat_xyzw, world approach_world (+Z) and/or closing_world (+Y, single axis uses minimal rotation), or rotation_vector_rad with rotation_frame world or tcp relative to current orientation. Translation frame independent. No guarantee of reach or clearance.'
            if f['name']=='lower_until_support':
                p['properties']['motion_criteria']=SCHEMA
                f['description']=f['description'].replace(' Separate top-level call only.','')+' Optional move convergence criteria do not prove support.'
            if f['name']=='workspace':
                f['description']=f['description'].replace('ends program with images','continues with measured metadata; latest image delivered to model after program')+' Standalone programs may also call lower_until_support. Read physical_feedback before proceeding.'
        return tools

    def follow(self,a,invoke):
        rec=self.plans.get(a.get("ref")) if isinstance(a.get("ref"),str) else None
        if rec and "orientation" in rec["args"] and not getattr(self,"g2",False):
            # Resolve relative rotations exactly once; intermediate waypoints must not reapply a delta.
            if a.get("route")!="carry":raise ValueError("use direct execute_plan for extended orientations")
        return super().follow(a,invoke)

    def prepare_motion(self,name,args,state):
        if name=='move' and isinstance(args,dict) and 'orientation' in args:
            a=dict(args)
            opts={}
            if 'motion_criteria' in a:opts['motion_criteria']=criteria(a.pop('motion_criteria'))
            target=resolve_pose(a,state,self.snapshot)
            return dict(target,**opts),dict(xyz=target['xyz'],quat=target['quat'],**opts),54
        if name=='lower_until_support' and isinstance(args,dict) and 'motion_criteria' in args:
            a=dict(args)
            c=criteria(a.pop('motion_criteria'))
            target,cmd,n=super().prepare_motion(name,a,state)
            return dict(target,motion_criteria=c),dict(cmd,motion_criteria=c),n
        return super().prepare_motion(name,args,state)

"""Opt-in R02-S command semantics; default production Local is unchanged."""
import copy
import numpy as np
from r01_a11 import Local,TOOLS
from r01_short import tool
from r02_motion_criteria import criteria
from limits13 import preflight

SCHEMA=dict(type='object',properties={k:dict(type='number',exclusiveMinimum=0) for k in ('position_m','rotation_rad')},required=['position_m','rotation_rad'],additionalProperties=False)

def tools():
    out=copy.deepcopy(TOOLS)
    move=next(t['function'] for t in out if t['function']['name']=='move')
    move['parameters']['properties']['motion_criteria']=SCHEMA
    move['description']+=' Optional motion_criteria requests position convergence in metres and rotation convergence in radians. It is not task success, safety or an accuracy guarantee. Default 0.003m/0.045rad; finite 54-step segment remains. Inspect actual residual and velocity.'
    out.append(tool('maintain_pose','Advance physical time while controlling the current measured pose or last authorized move target. Preserve jaw command without re-closing. Requires current load evidence when holding. Completion is not a stopped-body or task-success guarantee. Finite segment, 1 to 54 control steps of 0.05s; may be interrupted by protection.',dict(reference=dict(type='string',enum=['current_state','last_target']),steps=dict(type='integer',minimum=1,maximum=54)),['reference','steps']))
    return out

class Candidate(Local):
    last_motion=None
    @property
    def model_tools(self):return tools()
    def current(self):
        state=super().current()
        if 'measured_qvel' in self.arm.data:state['measured_joint_velocity_rad_s']=self.arm.data['measured_qvel'][:7].tolist()
        state['motion_capabilities']=dict(default_convergence=criteria(None),segment_steps=54,requested_precision='not guaranteed',pose_maintenance=True)
        return state
    def prepare_motion(self,name,args,state):
        if name=='move' and isinstance(args,dict) and 'motion_criteria' in args:
            c=criteria(args['motion_criteria'])
            target,cmd,n=super().prepare_motion(name,{k:v for k,v in args.items() if k!='motion_criteria'},state)
            return dict(target,motion_criteria=c),dict(cmd,motion_criteria=c),n
        if name=='maintain_pose':
            if type(args)!=dict or set(args)!={'reference','steps'}:raise ValueError('hold_arguments')
            n=args['steps']
            if type(n)!=int or not 1<=n<=54:raise ValueError('hold_window')
            if args['reference']=='current_state':target=dict(xyz=state['eef'],quat=state['quat'])
            elif args['reference']=='last_target' and self.last_motion is not None:target=copy.deepcopy(self.last_motion)
            else:raise ValueError('hold_reference_unavailable')
            preflight(np.array(state['eef']),[np.array(target['xyz'])],state['base_z'],state['surface'],upper=state.get('workspace_upper_z'))
            return dict(target,reference=args['reference']),dict(target,hold_steps=n),n
        return super().prepare_motion(name,args,state)
    def actor(self,cid,name,args):
        r=super().actor(cid,name,args)
        if name=='move' and r['status'] in ('motion_completed','partial') and 'resolved' in r and not self.unknown:
            self.last_motion=copy.deepcopy(r['resolved'])
        return r

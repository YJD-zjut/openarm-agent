"""Opt-in for Bound only. Express existing close requirements, never synthesize IDs."""
from copy import deepcopy


def close_schema(tools):
    tools=deepcopy(tools)
    f,=[t['function'] for t in tools if t['function']['name']=='execute_robot_action']
    p=f['parameters']
    if not {'contact_ref','snapshot_id'}<=p['properties'].keys():
        raise ValueError('not_bound_close_interface')
    p.setdefault('allOf',[]).append({
        'if':{'properties':{'action':{'const':'gripper'},'gripper_command':{'const':'close'}},
              'required':['action','gripper_command']},
        'then':{'required':['snapshot_id','contact_ref'],
                'properties':{k:{'type':'string','minLength':1} for k in ('snapshot_id','contact_ref')}}})
    return tools


class BoundClose:
    def tools_for(self,sim,tools):
        return close_schema(super().tools_for(sim,tools))

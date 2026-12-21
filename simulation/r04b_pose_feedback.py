"""Isolated Panda feedback candidate. Existing validators and dispatch remain authoritative."""
from copy import deepcopy
from r04b_tasks import Tasks

class PoseFeedback(Tasks):
    @property
    def model_tools(self):
        tools=deepcopy(super().model_tools)
        for item in tools:
            f=item['function']
            if f['name'] in ('move','preview_move'):
                if f['name']=='preview_move':
                    f['description']='Required: exactly one of yaw_world_rad and orientation. '+f['description']
                f['parameters']['oneOf']=[{'required':[k]} for k in ('yaw_world_rad','orientation')]
        return tools

    def prepare_motion(self,name,args,state):
        try:
            return super().prepare_motion(name,args,state)
        except ValueError as exc:
            if name=='move' and type(args) is dict:
                keys=set(args)&{'orientation','yaw_world_rad'}
                if not keys and str(exc)=='invalid_contract':
                    raise ValueError('invalid_contract: missing rotation; supply exactly one of yaw_world_rad or orientation') from exc
                if len(keys)==2 and str(exc)=='orientation conflict':
                    raise ValueError('orientation conflict: choose only one of yaw_world_rad or orientation') from exc
            raise

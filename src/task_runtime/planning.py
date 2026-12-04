"""Full-skill preparation coordinator over existing geometry and a MoveIt port.

No Agent call inside preparation, no fallback motion, and no physical policy
values are introduced. Planning port supplies approved settings/real services.
"""
from copy import deepcopy


class SessionPlanner:
    def __init__(self, geometry, scenes, planning_port):
        self.geometry,self.scenes,self.port=geometry,scenes,planning_port

    def prepare_grasp(self,state,parameters):
        preview,obj=self.geometry.grasp(state,parameters)
        if obj is None:return {'status':'failed','error':'target_geometry_unavailable','evidence':preview}
        self.scenes.update_world(obj,revision=preview['revision'])
        candidates=[];failures=[]
        for index,candidate in enumerate(preview['candidates']):
            result=self.port.prepare_grasp_candidate(state,candidate,index)
            if result['status']=='succeeded':
                candidates.append(result['bundle'])
                if parameters.get('return_alternatives') is not True:break
            else:failures.append({'candidate_id':index,'result':result})
        if not candidates:return {'status':'failed','error':'no_complete_grasp_candidate',
            'evidence':{'geometry':preview,'planning_failures':failures}}
        selected=deepcopy(min(candidates,key=lambda c:c['ranking_cost']))
        selected['candidate_alternatives']=deepcopy(candidates)
        return {'status':'succeeded','bundle':selected,
            'object_updates':{obj['id']:{'world_object':obj,'source_revision':preview['revision'],
                'lifecycle':'WORLD','geometry_verified':preview.get('geometry_verified',False)}},
            'artifacts':{'destination_selection':deepcopy(parameters.get('destination_selection'))},
            'evidence':{'candidate_count':len(candidates),'failures':failures,
                        'geometry_limitations':preview.get('blockers',[])}}

    def validate_grasp(self,bundle,state):return self.port.validate_grasp(bundle,state)
    def revalidate_motion(self,bundle,state):return self.port.revalidate_motion(bundle,state)

    def _selection(self,state,parameters):
        return parameters or state['artifacts'].get('destination_selection') or {}

    def prepare_transport(self,state,parameters):
        try:preview=self.geometry.place(state,self._selection(state,parameters))
        except (ValueError,KeyError,TypeError) as exc:
            return {'status':'failed','error':'place_geometry_inputs:'+str(exc),'motion_commands':0}
        if preview['status']!='preview':return {'status':'failed','error':'place_geometry_unavailable','evidence':preview}
        return self.port.prepare_transport(state,preview)

    def prepare_place(self,state,parameters):
        try:preview=self.geometry.place(state,self._selection(state,parameters))
        except (ValueError,KeyError,TypeError) as exc:
            return {'status':'failed','error':'place_geometry_inputs:'+str(exc),'motion_commands':0}
        if preview['status']!='preview':return {'status':'failed','error':'place_geometry_unavailable','evidence':preview}
        return self.port.prepare_place(state,preview)

    def validate_place(self,bundle,state):return self.port.validate_place(bundle,state)

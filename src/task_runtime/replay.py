"""Explicit simulation backend for end-to-end workflow and real geometry tests.

No ROS imports, hardware commands, or fabricated real-world success claims.
"""
from copy import deepcopy
from pathlib import Path
import json
import numpy as np
from planning.prepare_place import prepare_place
from scene.manager import SceneManager, pose
from .openarm_backend import OpenArmBackend
from .executor import SkillExecutor, openarm_recipes
from .session import Journal, TaskSession


class MemoryScene:
    def __init__(self, initial, path=None):
        self.path=Path(path) if path else None
        self.scene=json.loads(self.path.read_text()) if self.path and self.path.exists() else deepcopy(initial)
        self.applied=[]
    def read(self): return deepcopy(self.scene)
    def apply(self,diff):
        self.applied.append(deepcopy(diff))
        for obj in diff.get('world',{}).get('collision_objects',[]):
            values=self.scene['world']['collision_objects'];values[:]=[o for o in values if o['id']!=obj['id']]
            if obj['operation']==0:values.append(deepcopy(obj))
        for attached in diff.get('robot_state',{}).get('attached_collision_objects',[]):
            values=self.scene['robot_state']['attached_collision_objects'];values[:]=[o for o in values if o['object']['id']!=attached['object']['id']]
            if attached['object']['operation']==0:values.append(deepcopy(attached))
        if self.path:self.path.write_text(json.dumps(self.scene,indent=2))
        return True


class Simulation:
    def __init__(self, scenes, cube):
        self.scenes,self.cube=scenes,deepcopy(cube)
        self.tcp=np.eye(4);self.tcp[:3,3]=[.26,-.03,.42]
        self.object_pose=np.eye(4);self.object_pose[:3,3]=[.26,-.03,.355]
        self.slide=.001;self.calls=[];self.place_bundle=None
        self.confirm_grasp=True;self.confirm_place=True;self.fail_at=None

    def result(self,name,**extra):
        self.calls.append(name)
        if self.fail_at==name:return {'status':'aborted','error':'injected_existing_guard_stop','robot':self.robot()}
        return {'status':'succeeded','robot':self.robot(),'simulated':True,**extra}
    def robot(self): return {'T_base_tcp':self.tcp.tolist(),'finger_slide_m':self.slide,'mock_object_pose':self.object_pose.tolist(),'source':'MOCK_NOT_PHYSICAL'}
    def prepare_grasp(self,state,params):
        return self.result('prepare_grasp',bundle={'candidate_id':'mock-candidate',
            'requires_open':True,'target_id':state['goal']['object_id'],
            'source_revision':state['observation']['revision'],'simulated':True})
    def validate_grasp(self,bundle,state):return self.result('validate_grasp')
    def open(self,bundle,ctx):self.slide=.044;return self.result('open')
    def pregrasp(self,bundle,ctx):return self.result('pregrasp')
    def final_approach(self,bundle,ctx):
        self.tcp[:3,3]=self.object_pose[:3,3]+[0,0,.0134]
        return self.result('final_approach')
    def close(self,bundle,ctx):self.slide=.026;return self.result('close',verdict='contact_candidate')
    def grasp(self,state,params):
        if not self.confirm_grasp:return self.result('verify_grasp',verdict='uncertain')
        return self.result('verify_grasp',verdict='confirmed',evidence={
            'revision':state['observation']['revision'], 'world_revision':'initial-world',
            'base_tcp':self.tcp.tolist(),'base_object':self.object_pose.tolist(),
            'tcp_link':'openarm_right_hand_tcp','touch_links':['openarm_right_hand'],
            'vision_source':'MOCK_NOT_PHYSICAL'})
    def _place_bundle(self,state):
        x,y=np.meshgrid(np.linspace(.3,.5,20),np.linspace(-.1,.1,20))
        points=np.c_[x.ravel(),y.ravel(),np.full(x.size,.33)]
        oid=state['goal']['object_id'];local=self.scenes.records[oid]['tcp_object']
        preview=prepare_place(points,object_dimensions=[.05]*3,tcp_object=local,
            heading_base=[1,0,0],support_normal_hint=[0,0,1],clearance_m=0,
            preplace_offset_m=.08,revision=state['observation']['revision'])
        if preview['status']!='preview':raise ValueError('mock_place_geometry_failed')
        return preview
    def prepare_transport(self,state,params):return self.result('prepare_transport',bundle=self._place_bundle(state))
    def transport(self,bundle,ctx):self.tcp=np.array(bundle['preplace_base_tcp']);return self.result('transport')
    def prepare_place(self,state,params):
        self.place_bundle=self._place_bundle(state)
        return self.result('prepare_place',bundle=self.place_bundle)
    def validate_place(self,bundle,state):return self.result('validate_place')
    def place(self,*args):
        # Verifier protocol: (state, parameters); actuator protocol: (bundle,ctx).
        if 'goal' in args[0]:
            state=args[0]
            if not self.confirm_place:return self.result('verify_place',verdict='uncertain')
            obj=deepcopy(self.cube);obj['pose']=pose(self.object_pose)
            return self.result('verify_place',verdict='confirmed',evidence={
                'revision':state['observation']['revision'],'object_left_gripper':True,
                'object_in_target_region':True,'object_supported':True,
                'observed_object':obj,'vision_source':'MOCK_NOT_PHYSICAL'})
        self.tcp=np.array(args[0]['base_tcp']);self.object_pose=np.array(args[0]['base_object'])
        return self.result('place')
    def release(self,bundle,ctx):self.slide=.044;return self.result('release')


class MockObserver:
    def __init__(self,simulation):self.sim=simulation;self.count=0
    def capture(self,*,after=None,camera=None):
        self.count+=1
        return {'revision':'mock-frame-'+str(self.count),'available':True,'source':'MOCK_NOT_LIVE',
            'robot':self.sim.robot(),'object_updates':{},'after_request':after}


class ScriptedDecider:
    """Offline decision replay, NOT a claim to have called GPT."""
    def __init__(self):self.calls=[]
    def decide(self,state,choices):
        sequence={'OBSERVE':'prepare_grasp','GRASP_PREPARED':'grasp',
            'GRASP_CANDIDATE':'verify_grasp','GRASP_VERIFIED':'transport',
            'TRANSPORTED':'prepare_place','PLACE_PREPARED':'place','RELEASE_CANDIDATE':'verify_place'}
        skill=sequence.get(state['phase'],'stop');self.calls.append((state['phase'],skill))
        return {'skill':skill,'parameters':{},'reason':'explicit offline scripted decision'}


def build_replay(directory,scene_file):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    raw=json.loads(Path(scene_file).read_text());cube=next(o for o in raw['world']['collision_objects'] if o['id']=='current_target_red_cube')
    protected={o['id']:{'location':'world','value':o} for o in raw['world']['collision_objects'] if o['id']=='front_table'}
    protected.update({a['object']['id']:{'location':'attached','value':a} for a in raw['robot_state']['attached_collision_objects']})
    memory=MemoryScene(raw,directory/'mock_scene.json');scenes=SceneManager(memory,directory/'scene_state.json',protected)
    if cube['id'] not in scenes.records:scenes.update_world(cube,revision='initial-world')
    sim=Simulation(scenes,cube);backend=OpenArmBackend(planner=sim,actuators=sim,verifier=sim,scenes=scenes)
    journal=Journal(directory,{'object_id':cube['id'],'destination_id':'mock-visible-region'})
    saved=journal.state()['robot']
    if saved.get('source')=='MOCK_NOT_PHYSICAL':
        sim.tcp=np.array(saved['T_base_tcp']);sim.slide=saved['finger_slide_m']
        if 'mock_object_pose' in saved:sim.object_pose=np.array(saved['mock_object_pose'])
    executor=SkillExecutor(journal,openarm_recipes(backend),simulated=True)
    decider=ScriptedDecider();observer=MockObserver(sim)
    return TaskSession(journal,observer,decider,executor),sim,memory

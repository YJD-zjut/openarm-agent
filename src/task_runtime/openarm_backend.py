"""Concrete backend composition over existing planning, control and scene APIs.

Dependencies are explicit registered callables, not Agent-generated code or a
fallback Mock. Instantiation/import does not connect or send hardware commands.
The session's executor controls arming; this module never overrides a guard.
"""
from copy import deepcopy
from .session import encoded


class OpenArmBackend:
    def __init__(self, *, planner, actuators, verifier, scenes):
        self.planner, self.actuators, self.verifier, self.scenes = planner, actuators, verifier, scenes

    def prepare_grasp(self, ctx):
        # Planner performs ALL deterministic candidate/IK/path/dynamics checks.
        result = self.planner.prepare_grasp(ctx['state'],ctx['request']['parameters'])
        if result['status'] != 'succeeded': return result
        return {**result,'artifacts':{**result.get('artifacts',{}),'grasp_bundle':result['bundle'],'grasp_stage':'PREPARED'}}

    def validate_grasp(self, ctx):
        bundle=ctx['state']['artifacts']['grasp_bundle']
        requested=ctx['request']['parameters'].get('candidate_id',bundle.get('candidate_id'))
        if requested!=bundle.get('candidate_id'):
            if ctx['state']['artifacts'].get('grasp_stage')=='AT_CLOSING_REGION':
                return {'status':'failed','error':'changed_candidate_requires_new_preparation'}
            choices=bundle.get('candidate_alternatives',[])
            found=next((c for c in choices if c['candidate_id']==requested),None)
            if found is None:return {'status':'failed','error':'unknown_prepared_candidate'}
            bundle=found
        result=self.planner.validate_grasp(bundle,ctx['state'])
        return {**result,'artifacts':{**result.get('artifacts',{}),'grasp_bundle':bundle}}

    def open_prepared(self, ctx):
        bundle = ctx['state']['artifacts']['grasp_bundle']
        if not bundle['requires_open']:
            return {'status':'succeeded','evidence':{'opening_not_in_prepared_recipe':True}}
        return self.actuators.open(bundle,ctx)

    def pregrasp(self, ctx):
        return self.actuators.pregrasp(ctx['state']['artifacts']['grasp_bundle'],ctx)

    def final_approach(self, ctx):
        return self.actuators.final_approach(ctx['state']['artifacts']['grasp_bundle'],ctx)

    def close(self, ctx):
        # Completion only makes a candidate. Verification is a separate skill.
        result = self.actuators.close(ctx['state']['artifacts']['grasp_bundle'],ctx)
        if result['status'] == 'succeeded':
            oid=ctx['state']['goal']['object_id'];record=self.scenes.records[oid]
            from .verification import object_matrix
            tcp=result.get('robot',ctx['state']['robot'])['T_base_tcp']
            self.scenes.grasp_candidate(oid,tcp,object_matrix(record['object']),
                evidence_revision=record['revision'])
            result = {**result,'artifacts':{**result.get('artifacts',{}),'grasp_stage':'CLOSED'},'object_updates':{
                ctx['state']['goal']['object_id']:{'lifecycle':'GRASP_CANDIDATE',
                    'grasp_confirmed':False}}}
        return result

    def verify_grasp(self, ctx):
        result = self.verifier.grasp(ctx['state'],ctx['request']['parameters'])
        if result.get('verdict') != 'confirmed':
            return {**result,'status':'uncertain' if result.get('verdict')!='failed' else 'failed'}
        oid=ctx['state']['goal']['object_id']
        # Actual TCP and object pose originate from verification evidence.
        evidence=result['evidence']
        if self.scenes.records[oid]['state']=='WORLD':
            self.scenes.grasp_candidate(oid,evidence['base_tcp'],evidence['base_object'],
                evidence_revision=evidence['world_revision'])
        attached=self.scenes.attach(oid,grasp_confirmed=True,evidence_revision=evidence['revision'],
            link_name=evidence['tcp_link'],touch_links=evidence['touch_links'])
        return {**result,'status':'succeeded','object_updates':{
            oid:{'lifecycle':'ATTACHED','grasp_confirmed':True,
                 'tcp_object':attached['tcp_object'],'source_revision':evidence['revision']}}}

    def transport(self, ctx):
        bundle=self.planner.prepare_transport(ctx['state'],ctx['request']['parameters'])
        if bundle['status']!='succeeded':return bundle
        return self.actuators.transport(bundle['bundle'],ctx)

    def prepare_place(self, ctx):
        result=self.planner.prepare_place(ctx['state'],ctx['request']['parameters'])
        if result['status']!='succeeded':return result
        return {**result,'artifacts':{'place_bundle':result['bundle']}}

    def validate_place(self, ctx):
        return self.planner.validate_place(ctx['state']['artifacts']['place_bundle'],ctx['state'])

    def place(self, ctx):
        return self.actuators.place(ctx['state']['artifacts']['place_bundle'],ctx)

    def release(self, ctx):
        oid=ctx['state']['goal']['object_id']
        # Mark uncertainty before opening; a lost reply must not assume attachment.
        self.scenes.release_candidate(oid)
        result=self.actuators.release(ctx['state']['artifacts']['place_bundle'],ctx)
        return {**result,'object_updates':{oid:{'lifecycle':'RELEASE_CANDIDATE',
            'grasp_confirmed':False,'placement_confirmed':False}}}

    def verify_place(self, ctx):
        result=self.verifier.place(ctx['state'],ctx['request']['parameters'])
        e=result.get('evidence',{})
        if (result.get('verdict')!='confirmed' or e.get('object_left_gripper') is not True
                or e.get('object_in_target_region') is not True or e.get('object_supported') is not True):
            return {**result,'status':'uncertain' if result.get('verdict')!='failed' else 'failed'}
        oid=ctx['state']['goal']['object_id']
        self.scenes.confirm_release(oid,e['observed_object'],evidence_revision=e['revision'],
            released=True,in_region=True)
        return {**result,'status':'succeeded','object_updates':{oid:{'lifecycle':'WORLD',
            'placement_confirmed':True,'source_revision':e['revision'],
            'observed_pose':e['observed_object']['pose']}}}

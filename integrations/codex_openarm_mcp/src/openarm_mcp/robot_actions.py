"""Agent-facing right-arm primitives using the existing fixed guarded worker.

No ROS/control imports here. Relative intentions are converted from current FK
inside the worker, never into caller-supplied CAN/joint commands.
"""
import json
import subprocess
from uuid import uuid4
from .errors import AdapterError
from .contracts import execution_process_scope
from .skill_execution import ROOT,RUNNER


def schema():
    vector={'type':'array','minItems':3,'maxItems':3,'items':{'type':'number'}}
    return {'type':'object','additionalProperties':False,
        'required':['action','assessment'],'properties':{
            'action':{'type':'string','enum':['move_relative','gripper']},'arm':{'type':'string','enum':['right'],'default':'right'},
            'snapshot_id':{'type':'string'},
            'frame':{'type':'string','enum':['base','tcp'],'description':'base translation is in openarm_body_link0; rotation premultiplies orientation about CURRENT TCP. tcp translation/rotation use current TCP axes; rotation postmultiplies.'},
            'translation_m':dict(vector),'rotation_vector_rad':dict(vector),
            'gripper_command':{'type':'string','enum':['open','close','release'],'description':'Original measured slide targets: open/release .044m, guarded close .012m. Slide is not inner jaw opening or grasp proof. Original force/speed/steps unchanged.'},
            'assessment':{'type':'object','additionalProperties':False,'required':['holding_state','reason'],
                'properties':{'holding_state':{'type':'string','enum':['empty','candidate','holding','unknown']},
                    'reason':{'type':'string','minLength':1,'maxLength':2048},
                    'ready_to_close':{'type':'boolean'},'concrete_blockers':{'type':'array','items':{'type':'string'}}}}},
        'allOf':[{'if':{'properties':{'action':{'const':'move_relative'}}},
            'then':{'required':['frame','translation_m','rotation_vector_rad'],
                    'not':{'required':['gripper_command']}},
            'else':{'required':['gripper_command'],'not':{'anyOf':[{'required':['frame']},{'required':['translation_m']},{'required':['rotation_vector_rad']}]}}},
            {'if':{'properties':{'action':{'const':'gripper'},'gripper_command':{'const':'close'}},'required':['action','gripper_command']},
             'then':{'properties':{'assessment':{'required':['ready_to_close','concrete_blockers']}}}}]}


def model_schema():
    """Flat tool discovery contract; original action-dependent validation stays below.

    Native tool conversion erased the conditional allOf into unknown & unknown.
    Expose named fields while validating the unchanged strict schema BEFORE jobs.
    """
    result=schema();result.pop('allOf')
    result['properties']['action']['description']='move_relative requires frame, translation_m and rotation_vector_rad; gripper requires gripper_command. Do not mix motion and gripper fields.'
    result['properties']['translation_m']['description']='Required for move_relative: relative translation in metres, three components.'
    result['properties']['rotation_vector_rad']['description']='Required for move_relative: rotation vector in radians, three components; use zeros for no rotation.'
    result['properties']['assessment']['properties']['ready_to_close']['description']='Required only for close; evidence-supported closing readiness, not grasp success.'
    result['properties']['assessment']['properties']['holding_state']['description']='Your latest evidence-based object assessment. An unconfirmed empty-close outcome is not unknown robot motion; actual contact_candidate/attachments/release_pending still apply.'
    return result


class RobotActions:
    def __init__(self,store,*,armed=False):self.store,self.armed=store,armed

    def call(self,arguments):
        from jsonschema import validate,ValidationError
        try:
            validate(arguments,schema())
            json.dumps(arguments,allow_nan=False)
        except (ValidationError,ValueError) as error:raise AdapterError('invalid_arguments','Use finite right move_relative vectors with frame/metres/rotation-vector radians, or gripper_command, and assessment={holding_state: empty|candidate|holding|unknown, reason: current evidence}; holding:boolean is not accepted. close additionally needs ready_to_close and concrete_blockers.') from error
        if not self.armed:return {'status':'rejected','failure_type':'execution_not_armed','motion_attempted':False}
        args=dict(arguments);sid=args.pop('snapshot_id',None) or self.store.latest_id()
        snap=self.store.get(sid)
        if not snap['frames'] or any(f.get('source')!='robot_bridge' for f in snap['frames'].values()):
            raise AdapterError('live_snapshot_required','Basic actions need a captured live observation, not replay.')
        from .task_evidence import persist
        payload={'request':args,'snapshot_reference':persist(snap)}
        bundle='general_'+uuid4().hex
        argv=['/usr/bin/python3',str(RUNNER),'--skill','robot_action','--bundle-id',bundle,'--execute']
        with execution_process_scope(tuple(argv)):
            completed=subprocess.run(argv,input=json.dumps(payload,allow_nan=False),cwd=ROOT,capture_output=True,text=True,check=False)
        failure = 'executor_process_failed'
        if completed.returncode == 0:
            try:
                receipt = json.loads(completed.stdout)
                json.dumps(receipt,allow_nan=False)
                if (not isinstance(receipt,dict) or receipt.get('bundle_id')!=bundle
                        or not isinstance(receipt.get('motion_attempted'),bool)
                        or not isinstance(receipt.get('status'),str) or not receipt['status']
                        or receipt.get('action',args['action'])!=args['action']):
                    raise ValueError('invalid_receipt')
                if receipt['status']=='succeeded' and (
                        receipt.get('action')!=args['action'] or not receipt['motion_attempted']
                        or (args['action']=='move_relative' and receipt.get('motion_completed') is not True)):
                    raise ValueError('contradictory_success')
                return receipt
            except (ValueError,TypeError):
                failure = 'invalid_or_mismatched_executor_receipt'
        return {'status':'unknown','failure_type':failure,'bundle_id':bundle,
                'motion_attempted':True,'partial_motion_possible':True,
                'artifacts':str(ROOT/'integrations/codex_openarm_mcp/runtime/skills'/bundle),
                'next_step':'Inspect retained execution evidence. Motion cannot be excluded. Never replay.'}

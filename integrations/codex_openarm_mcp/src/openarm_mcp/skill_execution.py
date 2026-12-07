"""One opt-in MCP tool; fixed subprocess, fixed skill, no caller paths or commands."""
import json
from pathlib import Path
import re
import subprocess
from threading import Lock

from .contracts import execution_process_scope
from .errors import AdapterError

ROOT=Path(__file__).resolve().parents[4]
RUNNER=ROOT/'integrations/codex_openarm_mcp/execution_worker/runner.py'


def schema():
    return {'type':'object','properties':{'skill':{'type':'string','enum':['move_to_observation_pose','approach','visual_align','grasp','lift','retreat_for_observation']},
        'bundle_id':{'type':'string','pattern':'^[a-zA-Z0-9_-]{1,80}$'}},
        'required':['skill','bundle_id'],'additionalProperties':False}


def continuous_schema():
    return {'type':'object','properties':{
        'steps':{'type':'array','minItems':1,'maxItems':4,'items':{
            'type':'object','properties':{
                'skill':{'type':'string','enum':['approach','visual_align','grasp','lift']},
                'bundle_id':{'type':'string','pattern':'^[a-zA-Z0-9_-]{1,80}$'}},
            'required':['skill','bundle_id'],'additionalProperties':False}}},
        'required':['steps'],'additionalProperties':False}


class SkillExecution:
    def __init__(self,*,armed=False):
        self.armed=armed;self.lock=Lock()

    def call(self,arguments):
        if (type(arguments) is not dict or set(arguments)!={'skill','bundle_id'}
            or arguments['skill'] not in ('move_to_observation_pose','approach','visual_align','grasp','lift','retreat_for_observation') or type(arguments['bundle_id']) is not str
            or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',arguments['bundle_id'])):
            raise AdapterError('invalid_arguments','Only a registered observation-pose or approach bundle can be selected.')
        if not self.lock.acquire(blocking=False):
            raise AdapterError('skill_busy','A skill call is still in progress; do not repeat it.')
        try:
            argv=['/usr/bin/python3',str(RUNNER),'--skill',arguments['skill'],'--bundle-id',arguments['bundle_id']]
            if self.armed:argv.append('--execute')
            with execution_process_scope(tuple(argv)):
                completed=subprocess.run(argv,cwd=ROOT,capture_output=True,text=True,check=False)
            if completed.returncode!=0:
                raise AdapterError('executor_process_failed','Execution worker did not return a confirmed result; inspect session logs, do not retry automatically.')
            result=json.loads(completed.stdout)
            result['mcp_execution_armed']=self.armed
            return result
        finally:self.lock.release()

    def call_continuous(self, arguments):
        """Execute a fixed, ordered set of existing guarded bundles once."""
        if type(arguments) is not dict or set(arguments) != {'steps'}:
            raise AdapterError('invalid_arguments','A fixed ordered steps list is required.')
        steps=arguments['steps']
        if type(steps) is not list or not 1 <= len(steps) <= 4:
            raise AdapterError('invalid_arguments','One to four registered steps are required.')
        # Validate the entire request before the first possible physical effect.
        order=('approach','visual_align','grasp','lift')
        previous=-1
        seen=set()
        for step in steps:
            if (type(step) is not dict or set(step) != {'skill','bundle_id'}
                or step['skill'] not in order or type(step['bundle_id']) is not str
                or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',step['bundle_id'])):
                raise AdapterError('invalid_arguments','Each step must select a registered bundle.')
            index=order.index(step['skill'])
            if (previous >= 0 and index != previous+1) or step['bundle_id'] in seen:
                raise AdapterError('invalid_arguments','Steps must be consecutive and bundles unique.')
            previous=index;seen.add(step['bundle_id'])
        if not self.lock.acquire(blocking=False):
            raise AdapterError('skill_busy','A skill call is still in progress; do not repeat it.')
        results=[]
        try:
            for step in steps:
                if type(step) is not dict or set(step) != {'skill','bundle_id'}:
                    raise AdapterError('invalid_arguments','Each step must contain only skill and bundle_id.')
                if step['skill'] not in ('approach','visual_align','grasp','lift') or not isinstance(step['bundle_id'],str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',step['bundle_id']):
                    raise AdapterError('invalid_arguments','Each step must select a registered bundle.')
                argv=['/usr/bin/python3',str(RUNNER),'--skill',step['skill'],'--bundle-id',step['bundle_id']]
                if self.armed:argv.append('--execute')
                with execution_process_scope(tuple(argv)):
                    completed=subprocess.run(argv,cwd=ROOT,capture_output=True,text=True,check=False)
                if completed.returncode != 0:
                    results.append({'skill':step['skill'],'bundle_id':step['bundle_id'],'status':'stopped','error':'executor_process_failed'})
                    break
                result=json.loads(completed.stdout); results.append(result)
                if result.get('status') != 'succeeded':
                    break
            from .attempt_result import classify
            last=results[-1] if results else {'status':'unknown'}
            decision=classify(last, completed_skills=[r.get('skill') for r in results[:-1] if r.get('status')=='succeeded'])
            return {'status':decision['status'],'steps':results,'attempt_decision':decision,'mcp_execution_armed':self.armed}
        finally:self.lock.release()

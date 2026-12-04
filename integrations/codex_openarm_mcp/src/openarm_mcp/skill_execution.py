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

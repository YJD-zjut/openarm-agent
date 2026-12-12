"""Persisted attempt identities. Queries never dispatch robot work."""
import asyncio
from contextlib import contextmanager
import fcntl
from pathlib import Path
import json
import math
import os
import re
from uuid import uuid4

from .errors import AdapterError


class AttemptJobs:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.tasks = {}
        self.task_id=os.environ.get('OPENARM_EXPERIMENT_ID') or None
        if self.task_id and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}',self.task_id):
            raise AdapterError('invalid_experiment_id','Use a stable launcher experiment ID, without path separators.')
        self.cursor=(self.directory/'tasks'/self.task_id/'current.json'
                     if self.task_id else self.directory/'current.json')

    @contextmanager
    def scene_access(self):
        self.directory.mkdir(parents=True,exist_ok=True)
        with (self.directory/'scene.lock').open('a') as lock:
            try:
                fcntl.flock(lock,fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
            yield not (self.directory/'scene_maintenance.json').exists()

    def path(self, identity):
        if type(identity) is not str or len(identity) != 32 or any(c not in '0123456789abcdef' for c in identity):
            raise AdapterError('invalid_attempt_id', 'Use the returned attempt identity.')
        return self.directory / (identity + '.json')

    def save(self, identity, body):
        path = self.path(identity)
        if path.exists():
            previous=json.loads(path.read_text())
            body={**{k:previous[k] for k in ('operation_number','after_operation','task_id') if k in previous},**body}
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix('.tmp')
        temporary.write_text(json.dumps(body))
        temporary.replace(path)

    def current_identity(self):
        # The active lock takes precedence after a crash before the cursor write.
        for path in (self.directory/'active.json',self.cursor):
            if path.exists():return json.loads(path.read_text())['attempt_id']
        raise AdapterError('attempt_not_found','No current operation; submit an action first.')

    def start_or_get(self, identity, operation, after_operation=None):
        """Omitted identity means get-or-start, NEVER infer a new physical action.

        A new action explicitly names the preceding integer operation number.
        Repeating that transition returns the saved successor even after restart;
        neither argument equality nor a lost response can create a second motion.
        """
        if identity is not None:
            if after_operation is not None:raise AdapterError('invalid_arguments','Use attempt_id or after_operation, not both.')
            return self.start(identity,operation)
        if after_operation is not None and (type(after_operation) is not int or after_operation<1):
            raise AdapterError('invalid_arguments','after_operation must be the returned positive operation_number.')
        try:current=self.status(self.current_identity())
        except AdapterError as error:
            if error.code!='attempt_not_found' or after_operation is not None:raise
            return self.start(uuid4().hex,operation,implicit=True)
        if after_operation is None:return current
        # Immutable predecessor relation, not equality of motion parameters.
        for path in self.directory.glob('????????????????????????????????.json'):
            saved=json.loads(path.read_text())
            if saved.get('task_id')==self.task_id and saved.get('after_operation')==after_operation:return self.status(path.stem)
        if current.get('operation_number')!=after_operation:
            raise AdapterError('operation_changed','Query current status; after_operation does not identify the current completed operation.')
        if current.get('status')!='finished':
            return current
        result=current.get('result',{}).get('structured_content') or {}
        # Legacy invalid_attempt_skill is an early server guard, before prepare.
        # All other stopped/unknown results retain the original no-replay policy.
        legacy_parameter_rejection=(result.get('failure_type')=='invalid_attempt_skill'
            and not result.get('motion_attempted') and not result.get('receipts')
            and not result.get('stage_result'))
        if result.get('status') in ('stopped','unknown') and not (
                result.get('status')=='stopped' and legacy_parameter_rejection):
            return current
        return self.start(uuid4().hex,operation,after_operation=after_operation)

    def start(self, identity, operation, *, after_operation=None, implicit=False):
        path = self.path(identity)
        if path.exists():
            return self.status(identity)
        if any(not task.done() for task in self.tasks.values()):
            raise AdapterError('attempt_busy', 'Query the active attempt before starting another.')
        # Exclusive creation also serializes separate MCP server instances.
        self.directory.mkdir(parents=True, exist_ok=True)
        lock = self.directory / 'active.json'
        try:
            with lock.open('x') as stream:
                json.dump({'attempt_id': identity}, stream)
        except FileExistsError:
            raise AdapterError('attempt_busy', 'A retained attempt exists; inspect its status, never replay it.')
        cursor=self.cursor
        cursor.parent.mkdir(parents=True,exist_ok=True)
        previous=json.loads(cursor.read_text()) if cursor.exists() else {}
        if (implicit and previous) or (after_operation is not None and previous.get('operation_number')!=after_operation):
            lock.unlink()
            return self.status(previous['attempt_id'])
        number=previous.get('operation_number',0)+1
        self.save(identity, {'status': 'running', 'attempt_id': identity,'operation_number':number,
                             **({'task_id':self.task_id} if self.task_id else {}),
                             **({'after_operation':after_operation} if after_operation is not None else {})})
        temporary=cursor.with_suffix('.tmp')
        temporary.write_text(json.dumps({'attempt_id':identity,'operation_number':number}))
        temporary.replace(cursor)

        async def run():
            try:
                result = await operation()
                self.save(identity, {'status': 'finished', 'attempt_id': identity,
                                     'result': result.model_dump(mode='json')})
                body=result.structured_content or {}
                uncertain=(body.get('status')=='unknown' or
                    body.get('status')=='stopped' and (body.get('motion_attempted') or
                        (body.get('stage_result') or {}).get('status')=='unknown'))
                if not uncertain:lock.unlink()
            except BaseException:
                self.save(identity, {'status': 'stopped', 'attempt_id': identity,
                                     'failure_type': 'execution_state_unknown_no_replay'})
                # Retain the lock after uncertain execution or server shutdown.
        self.tasks[identity] = asyncio.create_task(run())
        return self.status(identity)

    def status(self, identity=None):
        if identity is None:identity=self.current_identity()
        path = self.path(identity)
        if not path.exists():
            lock=self.directory/'active.json'
            if lock.exists() and json.loads(lock.read_text()).get('attempt_id')==identity:
                return {'status':'stopped','attempt_id':identity,'failure_type':'execution_state_unknown_no_replay'}
            raise AdapterError('attempt_not_found', 'No recorded attempt with this identity.')
        body = json.loads(path.read_text())
        if body['status'] == 'running' and identity not in self.tasks:
            return {**body, 'status': 'stopped', 'failure_type': 'owner_unavailable_no_replay'}
        return body

    async def wait(self, identity=None, seconds=60):
        """Bounded result wait; cancelling the query never cancels the motion."""
        if type(seconds) not in (int,float) or not math.isfinite(seconds) or not 0<=seconds<=120:
            raise AdapterError('invalid_wait_seconds','wait_seconds must be between 0 and 120.')
        body=self.status(identity)
        identity=body['attempt_id']
        task=self.tasks.get(identity)
        if body['status']=='running' and task is not None and seconds:
            await asyncio.wait({task},timeout=seconds)
        return self.status(identity)

"""Persisted attempt identities. Queries never dispatch robot work."""
import asyncio
from pathlib import Path
import json
import math

from .errors import AdapterError


class AttemptJobs:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.tasks = {}

    def path(self, identity):
        if len(identity) != 32 or any(c not in '0123456789abcdef' for c in identity):
            raise AdapterError('invalid_attempt_id', 'Use the returned attempt identity.')
        return self.directory / (identity + '.json')

    def save(self, identity, body):
        path = self.path(identity)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix('.tmp')
        temporary.write_text(json.dumps(body))
        temporary.replace(path)

    def start(self, identity, operation):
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
        self.save(identity, {'status': 'running', 'attempt_id': identity})

        async def run():
            try:
                result = await operation()
                self.save(identity, {'status': 'finished', 'attempt_id': identity,
                                     'result': result.model_dump(mode='json')})
                lock.unlink()
            except BaseException:
                self.save(identity, {'status': 'stopped', 'attempt_id': identity,
                                     'failure_type': 'execution_state_unknown_no_replay'})
                # Retain the lock after uncertain execution or server shutdown.
        self.tasks[identity] = asyncio.create_task(run())
        return self.status(identity)

    def status(self, identity):
        path = self.path(identity)
        if not path.exists():
            raise AdapterError('attempt_not_found', 'No recorded attempt with this identity.')
        body = json.loads(path.read_text())
        if body['status'] == 'running' and identity not in self.tasks:
            return {**body, 'status': 'stopped', 'failure_type': 'owner_unavailable_no_replay'}
        return body

    async def wait(self, identity, seconds=60):
        """Bounded result wait; cancelling the query never cancels the motion."""
        if type(seconds) not in (int,float) or not math.isfinite(seconds) or not 0<=seconds<=120:
            raise AdapterError('invalid_wait_seconds','wait_seconds must be between 0 and 120.')
        body=self.status(identity)
        task=self.tasks.get(identity)
        if body['status']=='running' and task is not None and seconds:
            await asyncio.wait({task},timeout=seconds)
        return self.status(identity)

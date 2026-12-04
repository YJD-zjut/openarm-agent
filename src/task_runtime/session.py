"""Durable Agent -> whole skill -> fresh evidence loop.

No ROS, motor thresholds, contact exceptions or timing policy in this module.
This workflow is an OFFLINE candidate until its real adapters are commissioned.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

OBSERVATIONS = ('observe_global', 'observe_local')
PHASE_CHOICES = {
    'OBSERVE': ('prepare_grasp',),
    'GRASP_PREPARED': ('grasp', 'prepare_grasp'),
    'GRASP_CANDIDATE': ('verify_grasp',),
    'GRASP_VERIFIED': ('transport', 'prepare_place'),
    'TRANSPORTED': ('prepare_place',),
    'PLACE_PREPARED': ('place', 'prepare_place'),
    'RELEASE_CANDIDATE': ('verify_place',),
    'COMPLETE': (), 'STOPPED': (),
    'INTERRUPTED': (), 'EXECUTION_UNKNOWN': (),
}
NEXT_PHASE = {
    'prepare_grasp': 'GRASP_PREPARED', 'grasp': 'GRASP_CANDIDATE',
    'verify_grasp': 'GRASP_VERIFIED', 'transport': 'TRANSPORTED',
    'prepare_place': 'PLACE_PREPARED', 'place': 'RELEASE_CANDIDATE',
    'verify_place': 'COMPLETE',
}


def encoded(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)


class Journal:
    """SQLite transactions serialize request claims and durable state transitions."""
    def __init__(self, directory, goal=None):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.directory/'session.sqlite', isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=FULL;
            CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY, body TEXT NOT NULL,
                status TEXT NOT NULL, result TEXT);
        ''')
        if self.db.execute('SELECT 1 FROM state').fetchone() is None:
            if goal is None: raise ValueError('new_session_requires_goal')
            initial = dict(session_id=uuid4().hex, goal=goal, phase='OBSERVE', version=0,
                observation=None, robot={}, robot_provenance=None, objects={}, artifacts={}, last_result=None,
                pending_request=None, disposition='active', workflow='offline_candidate_v1')
            self.db.execute('INSERT INTO state VALUES(1,?)', (encoded(initial),))
        elif goal is not None and self.state()['goal'] != goal:
            raise ValueError('existing_session_goal_mismatch')

    def close(self): self.db.close()

    def state(self):
        return json.loads(self.db.execute('SELECT body FROM state WHERE id=1').fetchone()[0])

    def event(self, kind, body):
        self.db.execute('INSERT INTO events(kind,body) VALUES(?,?)', (kind, encoded(body)))

    def save(self, state):
        self.db.execute('UPDATE state SET body=? WHERE id=1', (encoded(state),))

    def atomic(self, operation):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            result = operation()
            self.db.execute('COMMIT')
            return result
        except BaseException:
            self.db.execute('ROLLBACK')
            raise

    def observe(self, observation):
        """Camera frame revision does not rewrite task phase or erase geometry."""
        def commit():
            s = self.state()
            s['observation'] = deepcopy(observation)
            if observation.get('robot'):
                s['robot'].update(deepcopy(observation['robot']))
                s['robot_provenance']={'kind':'observation','revision':observation['revision'],
                    'source':observation.get('source','unspecified')}
            # Geometry updates are explicit, not inferred from a missing detection.
            for oid, update in observation.get('object_updates', {}).items():
                previous = s['objects'].get(oid, {})
                s['objects'][oid] = {**previous, **deepcopy(update)}
            s['version'] += 1
            self.save(s); self.event('observation', observation)
        self.atomic(commit)

    def claim(self, request):
        def commit():
            s = self.state()
            if s['disposition'] != 'active': raise ValueError('session_not_active')
            if request['expected_version'] != s['version']:
                raise ValueError('decision_state_changed')
            if s['pending_request'] is not None: raise ValueError('action_outcome_unresolved')
            # The UNIQUE ID claim is committed BEFORE any actuator callback.
            self.db.execute('INSERT INTO requests VALUES(?,?,?,NULL)',
                            (request['request_id'], encoded(request), 'STARTED'))
            s['pending_request'] = request['request_id']; self.save(s)
            self.event('skill_started', request)
        self.atomic(commit)

    def finish(self, request, result):
        def commit():
            s = self.state(); rid = request['request_id']
            if s['pending_request'] != rid: raise ValueError('request_not_pending')
            status = result['status']; skill = request['skill']
            if s['phase'] == 'EXECUTION_UNKNOWN' and status != 'unknown':
                s['phase'] = request['phase']
            if status not in ('succeeded', 'failed', 'uncertain', 'aborted', 'unknown'):
                raise ValueError('invalid_skill_outcome')
            s['last_result'] = {'request_id': rid, 'skill': skill, **deepcopy(result)}
            # Keep physical command/state feedback even on failure or uncertainty.
            if result.get('robot'):
                s['robot'].update(deepcopy(result['robot']))
                s['robot_provenance']={'kind':'skill_feedback','request_id':rid}
            for oid, update in result.get('object_updates', {}).items():
                s['objects'][oid] = {**s['objects'].get(oid, {}), **deepcopy(update)}
            s['artifacts'].update(deepcopy(result.get('artifacts', {})))
            if status == 'aborted': s['phase'] = 'INTERRUPTED'
            elif status == 'unknown': s['phase'] = 'EXECUTION_UNKNOWN'
            elif status == 'succeeded' and skill not in OBSERVATIONS:
                # Action completion != physical grasp/place success.
                if skill == 'verify_grasp' and result.get('verdict') != 'confirmed':
                    raise ValueError('grasp_verification_not_confirmed')
                if skill == 'verify_place' and result.get('verdict') != 'confirmed':
                    raise ValueError('place_verification_not_confirmed')
                s['phase'] = NEXT_PHASE[skill]
            if status != 'unknown': s['pending_request'] = None
            s['version'] += 1
            self.db.execute('UPDATE requests SET status=?,result=? WHERE id=?',
                            (status, encoded(result), rid))
            self.save(s); self.event('skill_finished', s['last_result'])
        self.atomic(commit)

    def stop(self, decision):
        def commit():
            s = self.state()
            # Preserve COMPLETE and unresolved/in-progress outcomes, never hide them.
            if s['phase'] != 'COMPLETE' and s['pending_request'] is None:
                s['phase'] = 'STOPPED'
            self.save(s); self.event('agent_stop', decision)
        self.atomic(commit)

    def void(self, reason):
        def commit():
            s = self.state(); s['disposition'] = 'void'
            self.save(s); self.event('void', {'reason': reason, 'hardware_commands': 0})
        self.atomic(commit)


class TaskSession:
    """One decision per logical skill; an unfinished skill never queries the Agent."""
    def __init__(self, journal, observer, decider, executor):
        self.journal, self.observer = journal, observer
        self.decider, self.executor = decider, executor

    def choices(self, state):
        from openarm_agent.skill_graph import manipulation_choices
        return manipulation_choices(state)

    def collect(self, after=None):
        try:
            observation = self.observer.capture(after=after)
            if not observation.get('revision'): raise ValueError('observation_revision_missing')
            self.journal.observe(observation)
            return observation
        except Exception as exc:
            # A failed new observation cannot silently leave the old view marked fresh.
            missing = {'revision': 'unavailable:'+uuid4().hex, 'available': False,
                       'error': str(exc), 'object_updates': {}}
            self.journal.observe(missing)
            return missing

    def recover(self):
        """Read status only after a crash/timeout; NEVER resubmit a claimed action."""
        state = self.journal.state()
        if state['disposition'] != 'active': return state
        rid = state['pending_request']
        if rid is None: return state
        row = self.journal.db.execute('SELECT body,status FROM requests WHERE id=?', (rid,)).fetchone()
        request = json.loads(row['body'])
        try: result = self.executor.status(rid)
        except Exception as exc: result = {'status': 'unknown', 'error': str(exc)}
        if result is None: result = {'status': 'unknown', 'error': 'executor_outcome_unavailable'}
        # A verification adapter may not promote an unconfirmed verdict.
        result = self.normalize(request['skill'], result)
        self.journal.finish(request, result)
        if result['status'] != 'unknown': self.collect(after=rid)
        return self.journal.state()

    @staticmethod
    def normalize(skill, result):
        if not isinstance(result, dict):
            return {'status': 'unknown', 'error': 'invalid_executor_result'}
        result = deepcopy(result)
        if result.get('status') not in ('succeeded','failed','uncertain','aborted','unknown'):
            return {'status': 'unknown', 'error': 'invalid_executor_outcome', 'raw_result': result}
        if (skill in ('verify_grasp','verify_place') and result['status'] == 'succeeded'
                and result.get('verdict') != 'confirmed'):
            result['status'] = 'uncertain'
        return result

    def step(self):
        state = self.journal.state()
        if state['disposition'] != 'active': return {'status': 'void'}
        if state['pending_request']: return {'status': 'unresolved', 'request_id': state['pending_request']}
        if state['phase'] in ('COMPLETE','STOPPED'): return {'status': state['phase'].lower()}
        if state['observation'] is None: self.collect(); state = self.journal.state()
        choices = self.choices(state)
        try:
            decision = self.decider.decide(deepcopy(state), choices)
            if decision.get('skill') not in choices: raise ValueError('skill_not_in_graph')
        except Exception as exc:
            self.journal.event('decision_error', {'error':str(exc), 'hardware_commands':0})
            return {'status':'decision_failed','error':str(exc)}
        self.journal.event('agent_decision', decision)
        if decision['skill'] == 'stop':
            self.journal.stop(decision)
            return {'status': 'stopped', 'decision': decision}
        request = dict(request_id=uuid4().hex, skill=decision['skill'],
            parameters=decision.get('parameters', {}), expected_version=state['version'],
            decided_unix_ns=time.time_ns(),
            observation_revision=state['observation']['revision'],
            phase=state['phase'], goal=state['goal'])
        self.journal.claim(request)
        try:
            if request['skill'] in OBSERVATIONS:
                observation = self.observer.capture(after=request['request_id'], camera=request['skill'])
                self.journal.observe(observation)
                result = {'status':'succeeded','observation_revision':observation['revision']}
            else:
                result = self.executor.execute(deepcopy(request), deepcopy(state))
            result = self.normalize(request['skill'], result)
        except Exception as exc:
            # Timeout/exception does not establish whether a physical command ran.
            result = {'status': 'unknown', 'error': str(exc)}
        self.journal.finish(request, result)
        if request['skill'] not in OBSERVATIONS and result['status'] != 'unknown':
            self.collect(after=request['request_id'])
        return {'status': result['status'], 'request': request, 'result': result}

    def run(self, *, max_decisions):
        trace = []
        for _ in range(max_decisions):
            item = self.step(); trace.append(item)
            if item['status'] in ('complete','stopped','void','unresolved','unknown','decision_failed'): break
            if self.journal.state()['phase'] == 'COMPLETE': break
        return {'state': self.journal.state(), 'trace': trace}

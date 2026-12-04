"""Durable composite skill dispatcher. Motor implementation remains injected.

All real operations default DISARMED. No motor parameters, thresholds, collision
exceptions, or controllers are defined or modified here.
"""
from copy import deepcopy
import json
import time
from .session import encoded


class SkillExecutor:
    """Each operation is {name, call(context), side_effect: bool}.

A skill recipe is built by code/planners, never by arbitrary model code. The
Agent chooses a registered skill/target/strategy/bundle; internal operations do
not query the Agent. Receipts survive both caller timeouts and process crashes.
"""
    def __init__(self, journal, recipes, *, hardware_enabled=False, simulated=False, status_resolver=None):
        self.journal, self.recipes = journal, recipes
        self.status_resolver = status_resolver
        self.hardware_enabled, self.simulated = hardware_enabled, simulated
        self.db = journal.db
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS skills(id TEXT PRIMARY KEY, result TEXT);
          CREATE TABLE IF NOT EXISTS operations(request_id TEXT, ordinal INTEGER,
            name TEXT, state TEXT, result TEXT, PRIMARY KEY(request_id,ordinal));
        ''')

    def status(self, request_id):
        row = self.db.execute('SELECT result FROM skills WHERE id=?', (request_id,)).fetchone()
        result = json.loads(row['result']) if row and row['result'] else None
        if (result is None or result.get('status') == 'unknown') and self.status_resolver is not None:
            resolved = self.status_resolver(request_id)  # read-only low-level status; never execute()
            if resolved is not None:
                result = resolved
                self.db.execute('UPDATE skills SET result=? WHERE id=?', (encoded(result),request_id))
        return result

    def execute(self, request, state):
        skill, rid = request['skill'], request['request_id']
        existing = self.db.execute('SELECT result FROM skills WHERE id=?', (rid,)).fetchone()
        if existing:
            return json.loads(existing['result']) if existing['result'] else {
                'status':'unknown','error':'operation_claimed_no_resubmission'}
        if skill not in self.recipes:
            return {'status':'failed','error':'skill_not_connected:'+skill,'motion_commands':0}
        # Recipe creation is pure planning/validation, no actuator I/O.
        try: operations = self.recipes[skill](deepcopy(request), deepcopy(state))
        except Exception as exc: return {'status':'failed','error':'recipe_failed:'+str(exc)}
        operations = list(operations)
        if not operations:
            return {'status':'failed','error':'empty_skill_recipe','motion_commands':0}
        if any(op['side_effect'] for op in operations) and not (self.hardware_enabled or self.simulated):
            return {'status':'failed','error':'hardware_adapter_disarmed','motion_commands':0}
        self.db.execute('INSERT INTO skills VALUES(?,NULL)', (rid,))
        context = {'request':deepcopy(request),'state':deepcopy(state),'results':[]}
        merged = {'status':'succeeded','operations':[],'robot':{},'object_updates':{},'artifacts':{},
                  'simulated':self.simulated}
        for index, op in enumerate(operations):
            if self.journal.state()['disposition'] != 'active':
                merged.update(status='uncertain',error='session_void_no_further_dispatch')
                break
            self.db.execute('INSERT INTO operations VALUES(?,?,?,?,NULL)',
                            (rid,index,op['name'],'STARTED'))
            start = time.monotonic()
            try: value = op['call'](context)
            except Exception as exc:
                value = {'status':'unknown' if op['side_effect'] else 'failed','error':str(exc)}
            if not isinstance(value, dict) or value.get('status') not in (
                    'succeeded','failed','uncertain','aborted','unknown'):
                value = {'status':'unknown','error':'operation_result_invalid'}
            self.db.execute('UPDATE operations SET state=?,result=? WHERE request_id=? AND ordinal=?',
                            (value['status'],encoded(value),rid,index))
            context['results'].append(deepcopy(value))
            # Each subsequent operation sees actual updated feedback, not old state.
            for name in ('robot','object_updates','artifacts'):
                merged[name].update(deepcopy(value.get(name, {})))
            context['state'].setdefault('robot', {}).update(deepcopy(value.get('robot', {})))
            context['state'].setdefault('artifacts', {}).update(deepcopy(value.get('artifacts', {})))
            for oid, update in value.get('object_updates', {}).items():
                objects=context['state'].setdefault('objects', {})
                objects[oid]={**objects.get(oid, {}), **deepcopy(update)}
            merged['operations'].append({'name':op['name'],'status':value['status'],
                                         'elapsed_s':time.monotonic()-start})
            for name in ('verdict','error','evidence','metrics'):
                if name in value: merged[name] = deepcopy(value[name])
            if value['status'] != 'succeeded':
                merged['status'] = value['status']; break
        self.db.execute('UPDATE skills SET result=? WHERE id=?', (encoded(merged),rid))
        return merged


def operation(name, callback, *, side_effect=False):
    return {'name':name,'call':callback,'side_effect':side_effect}


class FrozenPoseOperation:
    """Adapter to the EXISTING retained JTC -> frozen 6D implementation.

hooks_factory resolves current driver/state and prepared artifacts at dispatch;
no captured historical PID, coordinate or controller reference is hardcoded.
"""
    def __init__(self, hooks_factory, goal_provider, output_provider):
        self.hooks_factory, self.goal_provider = hooks_factory, goal_provider
        self.output_provider = output_provider

    def __call__(self, context):
        from execution.moveit_pose6d import run_chain
        request = context['request']
        result = run_chain(self.hooks_factory(context), self.goal_provider(context),
            self.output_provider(context), request['request_id']+':'+str(len(context['results'])))
        status = 'succeeded' if result.get('success') is True else 'failed'
        return {'status':status,'evidence':result,
                'artifacts':{'last_pose_execution':str(self.output_provider(context))}}


def grasp_recipe(backend):
    """Backend methods reuse approved operations; no new physical policy here."""
    def recipe(request,state):
        if state.get('artifacts',{}).get('grasp_stage')=='AT_CLOSING_REGION':
            return [operation('validate_prepared_grasp',backend.validate_grasp),
                    operation('execute_existing_closure',backend.close,side_effect=True)]
        return [
        operation('validate_prepared_grasp', backend.validate_grasp),
        operation('open_if_in_prepared_bundle', backend.open_prepared, side_effect=True),
        operation('execute_pregrasp_chain', backend.pregrasp, side_effect=True),
        operation('execute_final_approach', backend.final_approach, side_effect=True),
        operation('execute_existing_closure', backend.close, side_effect=True),
    ]
    return recipe


def openarm_recipes(backend):
    """One common entry for actual implementations, replay, and failure injection.

Backend is explicit. Missing adapters are reported, never replaced by Mock.
"""
    def one(name, method, effect=False):
        def recipe(request, state):
            callback = getattr(backend, method, None)
            if callback is None: raise ValueError('backend_method_missing:'+method)
            return [operation(name, callback, side_effect=effect)]
        return recipe
    return {
        'prepare_grasp':one('prepare_complete_grasp_bundle','prepare_grasp'),
        'grasp':grasp_recipe(backend),
        'verify_grasp':one('visual_verify_and_scene_attach','verify_grasp',True),
        'transport':one('execute_transport_chain','transport',True),
        'prepare_place':one('prepare_visual_place_bundle','prepare_place'),
        'place':lambda r,s:[operation('validate_place_bundle',backend.validate_place),
            operation('execute_place_chain',backend.place,side_effect=True),
            operation('release_existing_gripper_skill',backend.release,side_effect=True)],
        'verify_place':one('visual_verify_and_scene_world_update','verify_place',True),
    }

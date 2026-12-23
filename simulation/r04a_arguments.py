"""Opt-in pre-dispatch feedback. No controller, model, truth or replay access."""
from copy import deepcopy
import json
from jsonschema import Draft202012Validator


class NotStarted(ValueError):
    """Raised only by validation before calling an execution-capable handler."""
    def __init__(self, feedback):
        self.feedback = feedback
        super().__init__(feedback['error'])


def reject(code, **detail):
    raise NotStarted(dict(status='not_started', dispatched=False, error=code,
                          validation_stage='before_handler', **detail))


def validate_call(name, args, tools, action_schema, last_operation=None):
    offered = [t['function'] for t in tools if t['function']['name'] == name]
    if len(offered) != 1:
        reject('unknown_tool', available_tools=[t['function']['name'] for t in tools])
    schema = offered[0]['parameters']
    errors = list(Draft202012Validator(schema).iter_errors(args))
    if not errors and name in ('execute_robot_action', 'check_motion'):
        # Strip only explicitly offered envelope fields absent from the body schema.
        # Unknown arguments already failed the offered additionalProperties check.
        payload = {k:v for k,v in args.items() if k in action_schema['properties']}
        errors = list(Draft202012Validator(action_schema).iter_errors(payload))
    if errors:
        reject('invalid_arguments', issues=[dict(path=list(e.absolute_path),
                    rule=e.validator, message=e.message) for e in errors],
               allowed_fields=list(schema.get('properties', {})),
               required_fields=schema.get('required', []),
               **({'last_operation_number': last_operation} if last_operation is not None else {}),
               guidance='Correct the supplied arguments; no action or operation number was allocated.')
    try:
        json.dumps(args, allow_nan=False)
    except (ValueError, TypeError):
        reject('nonfinite_or_unserializable_arguments')
    if last_operation is not None:
        after = args.get('after_operation')
        if (last_operation and after != last_operation or
                not last_operation and after not in (None, 0)):
            reject('operation_identity', supplied_after_operation=after,
                   last_operation_number=last_operation,
                   guidance='Use the latest actual operation number. Rejection does not increment it.')


class ArgumentFeedback:
    """Mixin for new isolated trials. Historical policies remain unchanged."""
    def tools_for(self, sim, tools):
        result = deepcopy(tools)
        for tool in result:
            f = tool['function']
            if f['name'] in self.writes:
                p = f['parameters']
                if 'after_operation' in p.get('properties', {}):
                    # deepcopy(tools) preserves shared leaf aliases (e.g. integer
                    # index/pixel schemas); detach the field before annotating it.
                    p['properties']['after_operation'] = deepcopy(p['properties']['after_operation'])
                    p['properties']['after_operation']['description'] = (
                        'Latest completed/returned operation number; a rejected request does not increment it.')
                    if sim.ops and 'after_operation' not in p.setdefault('required', []):
                        p['required'].append('after_operation')
            if f['name'] in ('execute_robot_action', 'check_motion'):
                p = f['parameters']['properties']['assessment']['properties']
                p['concrete_blockers']['description'] = (
                    'Required for gripper close together with ready_to_close. '
                    'Provide observed blockers, or an empty array when none were observed; not a safety exemption.')
                if f['name'] == 'check_motion':
                    # Sim.solve already implements relative motion only, not a gripper dry run.
                    f['parameters']['properties']['action']['enum'] = ['move_relative']
        return result

    def validate_arguments(self, sim, name, args, tools):
        from backend import SCHEMA
        validate_call(name, args, tools, SCHEMA,
                      len(sim.ops) if name in self.writes else None)

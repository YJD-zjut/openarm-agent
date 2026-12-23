"""Independent source-level pure-read fallback checks; no actor or simulation."""
import ast
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import types


FIXED = 'a844e14564173dc3c173360c8a1a7b61ca223e66'


def main(cache, evidence):
    sources = {}

    def source(path):
        raw = subprocess.check_output(['git', '-C', cache, 'show', FIXED + ':' + path])
        sources[path] = hashlib.sha256(raw).hexdigest()
        return ast.parse(raw, filename=path)

    def function(path, name, namespace):
        node, = [n for n in source(path).body if isinstance(n, ast.FunctionDef) and n.name == name]
        exec(compile(ast.Module(body=[node], type_ignores=[]), path, 'exec'), namespace)
        return namespace[name]

    ns = dict(json=json)
    ns['validate_batch'] = function('simulation/r01_a11.py', 'validate_batch', ns)
    ns['parse'] = function('simulation/r03b_batch.py', 'parse', ns)
    protocol = function('simulation/r03c.py', 'protocol', ns)
    # The real mixin methods import this exact extracted protocol. Upstream
    # Session asset/refresh mixins and actors are deliberately not simulated.
    mod = types.ModuleType('r03c')
    mod.protocol = protocol
    sys.modules['r03c'] = mod

    class Base:
        def parse_calls(self, choice, snapshot, *, spatial):
            return protocol(choice, snapshot, spatial=spatial)

    def mixin(path, name, bases):
        node, = [n for n in source(path).body if isinstance(n, ast.ClassDef) and n.name == name]
        method, = [n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == 'parse_calls']
        # Retain a real class cell for super(), while selecting only the
        # original parse_calls method. No project control code is imported.
        cls = ast.ClassDef(name=name, bases=[ast.Name(id=b, ctx=ast.Load()) for b in bases],
                           keywords=[], body=[method], decorator_list=[])
        tree = ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[]))
        exec(compile(tree, path, 'exec'), ns)
        return ns[name]

    ns['Base'] = Base
    sensors = mixin('simulation/rua_r05/sensors.py', 'SensorSession', ['Base'])
    images = mixin('simulation/rua_r05/plan_image_view.py', 'PlanImageMixin', [])
    Combined = type('Combined', (images, sensors), {})
    obj = Combined()
    obj.diagnostic = None
    obj.unknown = obj.readonly = False
    snap = dict(snapshot_id='independent-source')
    rows = []

    def check(label, choice, snapshot, accepted):
        before = copy.deepcopy(choice)
        state = copy.deepcopy(obj.__dict__)
        try:
            result = obj.parse_calls(choice, snapshot, spatial=True)
            permitted = all(name != 'invalid_batch' for _, name, _ in result)
        except (ValueError, TypeError, KeyError):
            result = None
            permitted = False
        assert permitted == accepted, (label, result)
        assert choice == before and obj.__dict__ == state
        rows.append(dict(case=label, accepted=permitted, result=result))

    def choice(*names):
        return dict(finish_reason='tool_calls', message=dict(tool_calls=[dict(
            id='independent-' + str(i), type='function',
            function=dict(name=name, arguments=json.dumps(args)))
            for i, (name, args) in enumerate(names)]))

    root = Path(evidence) / 'raw/55dcfd803a3c432dbf9a158cd9d343e1'
    for turn in (42, 67):
        response = root / f'{turn}.response'
        raw = response.read_bytes()
        ch, = json.loads(raw)['choices']
        check(f'original-{turn}-candidate-parsing', ch, snap if turn == 42 else None, True)
        rows[-1]['response_sha256'] = hashlib.sha256(raw).hexdigest()
    image = ('plan_image', dict(ref='independent-preview', camera='agentview'))
    other_image = ('plan_image', dict(ref='independent-preview', camera='robot0_eye_in_hand'))
    check('dual-images', choice(image, other_image), snap, True)
    check('dual-images-no-snapshot', choice(image, other_image), None, False)
    for bad in ('move', 'gripper', 'observe', 'execute_plan', 'workspace'):
        check('image-with-' + bad, choice(image, (bad, {})), snap, False)
        check('history-with-' + bad, choice(('sensor_history', {}), (bad, {})), None, False)
    for bad_id in ('', None, 'independent-0'):
        ch = choice(image, other_image)
        ch['message']['tool_calls'][1]['id'] = bad_id
        check('invalid-identity-' + repr(bad_id), ch, snap, False)
    obj.diagnostic = dict(physical_stop='unknown')
    obj.unknown = obj.readonly = True
    check('isolated-history', choice(('last_receipt', {}), ('sensor_history', {})), None, True)
    check('isolated-projection', choice(image, other_image), snap, False)
    for a, b in (('last_receipt', 'sensor_history'), ('sensor_history', 'past_view')):
        check(a + '-and-' + b, choice((a, {}), (b, {})), None, True)
    data = dict(contributor='Monitor', fixed=FIXED, source_sha256=sources, cases=rows,
                model_calls=0, physics_steps=0,
                scope='Actual AST-extracted validator/protocol and two original parse_calls methods. '
                'Base explicitly bypasses upstream Session/PreviewSet extra fallbacks; no actors, '
                'actual image delivery, current-state binding, environment or full-session replay. '
                'Original 42/67 inputs admitted by candidate parsing does not change historical '
                'refusal reasons or prove execution. Actor and full driver claims remain separate.')
    Path(os.environ['R04_OUTPUT'], 'audit.json').write_text(json.dumps(data, indent=2))
    print(f'{len(rows)} independent fallback/protocol cases pass; actor scope explicitly excluded')


if __name__ == '__main__':
    main(*sys.argv[1:])

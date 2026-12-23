"""Opt-in translation notation. No implicit conversion of old world goals."""
from copy import deepcopy
from r01_api import vec


class WorldDeltaMixin:
    supports_world_delta = True

    @property
    def model_tools(self):
        tools = deepcopy(super().model_tools)
        for entry in tools:
            f = entry['function']
            if f['name'] not in ('move', 'preview_move'):
                continue
            options = f['parameters']['properties']['frame']['enum']
            if 'world_delta' not in options:  # preview may share the move schema
                options.append('world_delta')
            f['description'] = (
                'world_delta = xyz_m displacement along world axes from the current '
                'TCP at dispatch (preview uses its own current state); world = absolute '
                'endpoint. Rotation is independent. ' + f['description'])
        return tools

    def prepare_motion(self, name, args, state):
        if name != 'move' or type(args) is not dict or args.get('frame') != 'world_delta':
            return super().prepare_motion(name, args, state)
        # Convert exactly once before any continuation or rotation recursion.
        # The inherited resolver still checks state, snapshot, limits and load.
        origin = vec(state['eef'], 3)
        goal = origin + vec(args.get('xyz_m'), 3)
        absolute = dict(args, frame='world', xyz_m=goal.tolist())
        target, command, reserve = super().prepare_motion(name, absolute, state)
        return dict(target, frame='world_delta', origin_world_m=origin.tolist(),
                    delta_world_m=list(args['xyz_m'])), command, reserve

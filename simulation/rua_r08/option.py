"""Optional parameter contract only. No action, parsing, permission or retry."""
from copy import deepcopy

class Option:
    @property
    def model_tools(self):
        tools=deepcopy(super().model_tools)
        for t in tools:
            f=t['function']
            if f['name'] not in ('move','preview_move'):continue
            field=f['parameters']['properties'].get('continuation')
            if field is not None:
                field['description']=('Optional partial-result handling for a load ALREADY airborne at dispatch. '
                    'Requires empty=false, supported=false, opposed_recent=true. '
                    'Omission uses ordinary motion checks; no contact or holding is created by this option.')
        return tools


class DescentWindow:
    """Disclose the existing Panda segment contract; no execution overrides."""
    @property
    def model_tools(self):
        tools = deepcopy(super().model_tools)
        for tool in tools:
            f = tool['function']
            if f['name'] == 'lower_until_support':
                f['description'] += (
                    ' One paced segment per call, at most 54 control steps, no automatic '
                    'subdivision or continuation. A convergence timeout can lock motion. '
                    'A completed segment may end airborne without table support. '
                    'Another descent is available from a confirmed opposed airborne hold.'
                )
        return tools

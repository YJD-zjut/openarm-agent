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

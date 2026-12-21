"""Free Panda hold trials. Expose optional programs or identical non-program tools."""
from r04_workspace import Workspace

class Direct(Workspace):
    @property
    def model_tools(self):
        return [t for t in super().model_tools if t['function']['name']!='workspace']


# Order reversed across scenes. No condition, reference pose or action hints on wire.
PAIRS = {'R04S101':('R04C','blue cube',Workspace),
         'R04S102':('R04C','blue cube',Direct),
         'R04S103':('R04D','yellow rectangular box',Direct),
         'R04S104':('R04D','yellow rectangular box',Workspace)}

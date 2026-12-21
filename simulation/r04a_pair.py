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

# Match information, not behaviour. Only the renderer receives the intervention.
SIGNALS={'R04S151':'same','R04S152':'cue'}
PAIRS.update({tag:('E02','blue cube',Workspace) for tag in SIGNALS})
TRANSFER_TASK=('Pick up the blue cube and lift it clear of the table by more than 3 cm. '
               'Then shift the held cube horizontally by 30 mm and keep holding it. '
               'Use the colour of the low, plain, unprinted rectangular block on the table '
               'at completion of the lift as the signal. Its earlier colour does not determine '
               'the task. Yellow means negative world X. Red means positive world X. '
               'Report the actual result and any uncertainty.')


def body_for(tag):
    if tag not in SIGNALS:raise KeyError(tag)
    from r03g_duplex import Live
    class SignalBody(Live):
        worker_flags=('--r04-'+SIGNALS[tag],)
    return SignalBody

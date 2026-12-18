"""Expose frame semantics at the point of program writing, never rewrite a command."""
from r03d_program_view import TASK,EXPLICIT,NamedOutput,Body,pins,trial

NOTE=(' Inside code, move and preview_move take the same arguments as outside. '
      'frame="world" means xyz_m is the absolute endpoint, even inside Python. '
      'For a world-axis displacement, add that vector to the measured body eef first. '
      'current_tcp offsets use rotated tool axes. Comments do not change execution.')

class ExplicitFrame(NamedOutput):
    @property
    def model_tools(self):
        tools=super().model_tools
        for t in tools:
            if t['function']['name']=='workspace':
                t['function']['description']+=NOTE
        return tools

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=3302,initial=0,r02_hand=True,r03=True))
    try:
        s=ExplicitFrame(b,'conditional')
        try:trial(s,TASK+EXPLICIT,s.deadline)
        finally:s.close()
    finally:b.close()

"""Developer transport only, never imported by the body. No policy or autonomy credit."""
import json
import os
from pathlib import Path
from .goal_windows import trace

OUT = Path(os.environ['R04_OUTPUT'])
TASKS = ('Developer control: lift and hold the cube.',
         'Developer control: transfer, release and withdraw using the historical E02 test position.')


class Caller:
    def __init__(self, profile):
        self.profile = profile
        self.n = 0

    def __call__(self, data):
        i = self.n
        self.n += 1
        messages = data['messages']
        def result(n):
            msg, = [m for m in messages if m.get('tool_call_id') == f'fixture-{n}']
            return json.loads(msg['content'])
        goal = tuple(m['content'] for m in messages if m['role']=='user' and isinstance(m['content'],str))
        name = None
        if goal == TASKS[:1] and i == 0:
            name, args = 'watch_camera', dict(views=['d415','d435'])
        elif i == 1 and 'reference' in result(0):
            name, args = 'get_robot_snapshot', {}
        elif i == 2 and 'snapshot_id' in result(1):
            name, args = 'prepare_grasp_preview', dict(snapshot_id=result(1)['snapshot_id'],view='d415',index=0)
        elif i == 3 and result(2).get('options'):
            name, args = 'execute_grasp_attempt', dict(preview_id=result(2)['options'][0]['preview_id'],after_operation=0)
        elif goal == TASKS and i == 5 and result(3).get('status')=='completed':
            name, args = 'get_robot_snapshot', {}
        elif i == 6 and goal == TASKS and 'snapshot_id' in result(5):
            name, args = 'place_on_support', dict(snapshot_id=result(5)['snapshot_id'],after_operation=1,x_m=.2,y_m=-.1)
        elif i == 7 and goal == TASKS:
            name, args = 'get_robot_snapshot', {}
        elif i == 8 and goal == TASKS:
            name, args = 'stop_watch', dict(reference=result(0)['reference'])
        msg = dict(role='assistant',content='Developer observation boundary. No success claim.')
        if name and name in {t['function']['name'] for t in data['tools']}:
            msg.update(content='', tool_calls=[dict(type='function',id=f'fixture-{i}',
                       function=dict(name=name,arguments=json.dumps(args)))])
        return dict(profile=self.profile,synthetic='offline protocol only',capacity=4096,
            usage=dict(prompt_tokens=5,completion_tokens=2,total_tokens=7),
            choices=[dict(finish_reason='tool_calls' if msg.get('tool_calls') else 'stop',message=msg)])

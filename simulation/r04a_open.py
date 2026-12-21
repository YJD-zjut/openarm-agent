"""R04-A opt-in OpenArm policy; no new task macro or server launch."""
import sys
from r04a_arguments import ArgumentFeedback
from rua_r04.autonomous_stream import Trial
from rua_g2.service import Native
from study import run


class Recovery(ArgumentFeedback, Trial):
    pass


if __name__ == '__main__':
    tag, key, goal, condition, port, *modes = sys.argv[1:]
    if condition not in ('change', 'constant') or modes not in ([], ['thinking']):
        raise ValueError('invalid trial condition')
    thinking = modes == ['thinking']
    model = Native(262144, port=int(port), thinking=thinking, timeout=None)
    print(run(tag, model=model, effort='high' if thinking else 'low', limit=None,
              experiment=Recovery(key, goal, condition == 'change')))

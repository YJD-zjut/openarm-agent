"""Explicit optional-feedback development variant, unchanged natural task/body."""
import sys
from rua_r05m.guard_feedback import GuardFeedback
from rua_r05m.multi_task import MultiTask
from rua_r05m.client import MonitoredService
from study import run


class FeedbackMultiTask(GuardFeedback,MultiTask):
    pass


if __name__=='__main__':
    tag,port=sys.argv[1:]
    print(run(tag,model=MonitoredService(262144,port=int(port),timeout=10,
              thinking=False,run_id=tag),experiment=FeedbackMultiTask(),effort='low',limit=None))

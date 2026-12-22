"""A physically narrow tabletop object; no tool removal or prescribed solution."""
import sys
from rua_r05m.new_task import FIXTURES
from rua_r05m.semantic_trial import SemanticTask
from rua_r05m.client import MonitoredService
from study import run

CASE=('红色细长积木',0,((.004,-.123,.25,'red','box',(.09,.018,.035)),
                         (.058,.05,.1,'yellow','box',(.078,.049,.052))))


class BarTask(SemanticTask):
    def __init__(self,*,semantic_port):
        if FIXTURES.setdefault('R05N04',CASE)!=CASE:raise ValueError('fixture collision')
        super().__init__('R05N04',semantic_port=semantic_port)


if __name__=='__main__':
    tag,vlm_port,semantic_port=sys.argv[1:]
    print(run(tag,model=MonitoredService(262144,port=int(vlm_port),timeout=10,
        thinking=False,run_id=tag),experiment=BarTask(semantic_port=int(semantic_port)),
        effort='low',limit=None))

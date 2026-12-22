"""Natural original task with voluntary semantic queries; no prescribed tool use."""
import sys
from rua_r05m.new_task import NewTask
from rua_r05m.semantic_view import SemanticView
from rua_r05m.client import MonitoredService
from study import run


class SemanticTask(SemanticView,NewTask):
    pass


if __name__=='__main__':
    tag,vlm_port,semantic_port=sys.argv[1:]
    print(run(tag,model=MonitoredService(262144,port=int(vlm_port),timeout=10,
        thinking=False,run_id=tag),experiment=SemanticTask(semantic_port=int(semantic_port)),
        effort='low',limit=None))

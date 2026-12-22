"""Same natural task, optional Self query; no body-use recommendation."""
import sys
from rua_r05m.body_geometry import BodyGeometryView
from rua_r05m.semantic_bar_trial import BarTask
from rua_r05m.client import MonitoredService
from study import run


class BodyTask(BodyGeometryView,BarTask):
    pass


if __name__=='__main__':
    tag,vlm_port,semantic_port=sys.argv[1:]
    print(run(tag,model=MonitoredService(262144,port=int(vlm_port),timeout=10,
        thinking=False,run_id=tag),experiment=BodyTask(semantic_port=int(semantic_port)),
        effort='low',limit=None))

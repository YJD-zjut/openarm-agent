"""Explicit OpenArm-simulation entry for Monitor's optional Self query stack.

No hardware bridge is introduced. Native body/controller/permissions and
Monitor's existing natural task remain unchanged. Execution requires explicitly
provided existing VLM and segmentation service ports; nothing is started here.
"""
import sys
from rua_r05m.body_geometry import BodyGeometryView
from rua_r05m.semantic_bar_trial import BarTask


class BodyTask(BodyGeometryView,BarTask):
    pass


def main(argv=None):
    from rua_r05m.client import MonitoredService
    from study import run
    tag,vlm_port,semantic_port=sys.argv[1:]if argv is None else argv
    model=MonitoredService(262144,port=int(vlm_port),timeout=10,thinking=False,run_id=tag)
    return run(tag,model=model,experiment=BodyTask(semantic_port=int(semantic_port)),effort='low',limit=None)


if __name__=='__main__':print(main())

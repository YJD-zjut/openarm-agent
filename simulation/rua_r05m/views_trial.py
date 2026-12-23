"""Explicit optional OpenArm observation stack on the existing natural tasks.

No process/service starts here. Existing action APIs, task text, guards and
controller are inherited. New tools do not schedule observation or motion.
"""
from rua_r05m.window_pixels import WindowReview
from rua_r05m.body_geometry import BodyGeometryView
from rua_r05m.contact_feedback import ContactFeedback
from rua_r05m.new_task import NewTask


class ResearchViews(WindowReview, BodyGeometryView, ContactFeedback, NewTask):
    pass


def main(argv=None):
    import argparse
    from rua_r05m.client import MonitoredService
    from study import run
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tag')
    parser.add_argument('--vlm-port',type=int,required=True)
    parser.add_argument('--semantic-port',type=int,required=True)
    parser.add_argument('--task',choices=('R05N01','R05N02'),default='R05N01')
    args=parser.parse_args(argv)
    for port in (args.vlm_port,args.semantic_port):
        if not 1<=port<=65535:parser.error('explicit existing service ports required')
    model=MonitoredService(262144,port=args.vlm_port,timeout=10,thinking=False,run_id=args.tag)
    policy=ResearchViews(args.task,semantic_port=args.semantic_port)
    return run(args.tag,model=model,experiment=policy,effort='low',limit=None)


if __name__=='__main__':print(main())

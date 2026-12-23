"""Explicit optional OpenArm observation stack on the existing natural tasks.

No process/service starts here. Existing action APIs, task text, guards and
controller are inherited. New tools do not schedule observation or motion.
"""
from copy import deepcopy
from rua_r05m.window_pixels import WindowReview
from rua_r05m.body_geometry import BodyGeometryView
from rua_r05m.contact_feedback import ContactFeedback
from rua_r05m.new_task import NewTask


class OptionalViews(WindowReview, BodyGeometryView, ContactFeedback):
    # Describe the existing two stores accurately. Do not schedule a query,
    # identify a frame, or promise that a controller exposure always exists.
    system=WindowReview.system.replace(
        '后台默认不保存运动期原始帧。',
        '默认不自动订阅连续图像；控制器可能留下用于对准的稀疏快照，是否存在及时间以当前实际索引为准。'
        '已有快照与订阅流是不同来源，某类为空不代表另一类为空。')


    def setup(self):
        cfg,api,prompt,budget=super().setup()
        api=deepcopy(api)
        for tool in api:
            if tool['function']['name']=='prepare_grasp_preview':
                tool['function']['description']+=(' 这些尺寸是该复合抓取能力的兼容与验证范围，'
                    '不是夹爪物理开口上下限或完整可用开口；其他接口仍按各自条件独立判断。')
        return cfg,api,prompt,budget


class ResearchViews(OptionalViews, NewTask):
    pass


def build_client(tag, port, deployment_file=None, request_journal=None):
    from rua_r05m.client import MonitoredService
    if (deployment_file is None)!=(request_journal is None):
        raise ValueError('deployment file and separate request journal must be supplied together')
    options=dict(port=port,timeout=10,thinking=False,run_id=tag)
    if deployment_file is None:return MonitoredService(262144,**options)
    import json
    from pathlib import Path
    from rua_r05m.session_binding import BoundService
    return BoundService(262144,endpoint=json.loads(Path(deployment_file).read_bytes()),
                        journal=request_journal,**options)


def main(argv=None):
    import argparse
    from study import run
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tag')
    parser.add_argument('--vlm-port',type=int,required=True)
    parser.add_argument('--semantic-port',type=int,required=True)
    parser.add_argument('--task',choices=('R05N01','R05N02','E05-change','E05-constant','E05-other'),default='R05N01')
    parser.add_argument('--deployment-file',help='Optional fixed site identity from preflight')
    parser.add_argument('--request-journal',help='New separate directory for bound request receipts')
    args=parser.parse_args(argv)
    for port in (args.vlm_port,args.semantic_port):
        if not 1<=port<=65535:parser.error('explicit existing service ports required')
    if (args.deployment_file is None)!=(args.request_journal is None):
        parser.error('deployment file and request journal must be paired')
    model=build_client(args.tag,args.vlm_port,args.deployment_file,args.request_journal)
    policy=(OptionalViews(args.task.removeprefix('E05-'),semantic_port=args.semantic_port)
            if args.task.startswith('E05-')else ResearchViews(args.task,semantic_port=args.semantic_port))
    return run(args.tag,model=model,experiment=policy,effort='low',limit=None)


if __name__=='__main__':print(main())

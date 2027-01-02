"""Isolated Foundation integration. Neither body is constructed on import."""
import json
import sys
from .fixtures import RELOCATION


def inspect():
    # Resolve both *deployed* policy stacks, do not start a renderer or any model.
    from rua_r08f.runtime import Owner
    from rua_r08m.foundation import native, pilot
    from rua_r08m.foundation.controls import checks
    from rua_r05 import run
    from rua_r08m.episode import HERE
    from rua_r06.__main__ import select
    if native.Owner is not Owner or select(['panda','--'])[0] != run.__name__:
        raise RuntimeError('backend binding')
    checks()
    cfg, tools, *_ = pilot.Pilot(task=(HERE/'relocate.txt').read_text().strip(),
                                semantic_port=0).setup()
    names=[t['function']['name'] for t in tools]
    if len(set(names)) != len(names) or not {'feedback_settings','review_feedback',
            'full_receipt','plan_tcp_route'} <= set(names):
        raise RuntimeError('incomplete pilot')
    return dict(owner=Owner.__module__,panda=run.__name__,openarm=pilot.__name__,
                openarm_case=cfg['case'],openarm_tools=len(names),
                scope='imports, synthetic ownership checks and Pilot.setup only')


def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    if argv==['inspect']:
        print(json.dumps(inspect(),sort_keys=True))
        return
    if argv[:2]==['panda','--']:
        from rua_r06.__main__ import main as panda
        return panda(argv)
    if argv[:3]==['openarm','--','--local-basalt']:
        from argparse import ArgumentParser
        from .desktop import start
        from .routing import PROFILES
        parser=ArgumentParser(allow_abbrev=False)
        parser.add_argument('tag')
        parser.add_argument('--fixture',choices=[*RELOCATION,'pulse','unrelated','steady',*PROFILES],default='ordinary')
        parser.add_argument('--light-visual',action='store_true')
        parser.add_argument('--defer-visual',action='store_true')
        parser.add_argument('--workspace',choices=['off','offer','request','notebook','indexed','duplex','coder','coder-sealed'],default='off')
        parser.add_argument('--geometry',choices=['raw','bound','desk','area','batch','seeded','relative','departure','clearance','inspection','observed'],default='raw')
        parser.add_argument('--history',choices=['compact','archive','series','journal','receipts','vision_window','task_window','current_window','event_window','measured_window','rolling_window','linked_window','table_window','glance','watch','surface','cue','watch_cue'],default='compact')
        parser.add_argument('--feedback',choices=['visual','samples','live','serial','off'],default='visual')
        return start(**vars(parser.parse_args(argv[3:])))
    if argv[:2]==['openarm','--'] and len(argv)>2:
        from rua_r08m.foundation import pilot
        old=sys.argv
        try:
            sys.argv=[pilot.__name__,*argv[2:]]
            pilot.library()
            return pilot.main(pilot.Pilot)
        finally:
            sys.argv=old
    raise SystemExit('python -m rua_r08f inspect | (panda|openarm) -- <backend arguments>')


if __name__=='__main__':
    main()

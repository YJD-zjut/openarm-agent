"""R06 common launcher. Keep inherited entry available unchanged."""
from rua_r05.__main__ import select,main as inherited
import sys


def main(argv):
    module,rest=select(argv)
    if module!='rua_r05.run':
        return inherited(argv)
    from rua_r05 import run
    from rua_r06.read_pair import PlanReads
    import argparse
    profile=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    profile.add_argument('--signal',choices=('cue','other','late'))
    profile.add_argument('--review-mode',choices=('live','serial'))
    options,rest=profile.parse_known_args(rest)
    if bool(options.signal)!=bool(options.review_mode):
        profile.error('signal and review mode must be specified together')
    args=run.arguments(rest)
    if not args.id.startswith('R06S'):
        raise ValueError('R06 trial identity required')
    return run.run(args,plan_read_mixin=PlanReads,**vars(options))


if __name__=='__main__':
    main(sys.argv[1:])

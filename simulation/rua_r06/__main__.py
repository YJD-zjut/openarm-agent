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
    from rua_r06.signal import PROFILES
    profile.add_argument('--signal',choices=tuple(PROFILES.values()))
    profile.add_argument('--review-mode',choices=('live','serial','early-live','early-serial','early-pull','frame-live','frame-serial','latest-live','latest-serial','latest-after','latest-during'))
    profile.add_argument('--motion-monitor',action='store_true')
    profile.add_argument('--memory-index',action='store_true')
    options,rest=profile.parse_known_args(rest)
    indexed=vars(options).pop('memory_index')
    monitored=options.motion_monitor
    del options.motion_monitor
    if bool(options.signal)!=bool(options.review_mode):
        profile.error('signal and review mode must be specified together')
    args=run.arguments(rest)
    if not args.id.startswith(('R06S','R07S','R08S')):
        raise ValueError('R06, R07 or R08 trial identity required')
    args.motion_monitor=monitored
    policy=PlanReads
    if monitored:
        if not args.plan_images or not args.sensor_stream:
            profile.error('motion monitor requires plan images and sensor stream')
        from rua_r06.monitoring import MonitoredMotion
        policy=type('MonitoredPlans',(MonitoredMotion,PlanReads),{})
    if indexed:
        if not args.memory_file or not args.plan_images:
            profile.error('memory index requires a journal and plan image session')
        from rua_r06.memory_catalogue import Catalogue
        policy=type('IndexedPlans',(Catalogue,policy),{})
        args.memory_index=True
    return run.run(args,plan_read_mixin=policy,**vars(options))


if __name__=='__main__':
    main(sys.argv[1:])

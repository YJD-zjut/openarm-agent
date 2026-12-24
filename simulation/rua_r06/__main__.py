"""R06 common launcher. Keep inherited entry available unchanged."""
from rua_r05.__main__ import select,main as inherited
import sys


def main(argv):
    module,rest=select(argv)
    if module!='rua_r05.run':
        return inherited(argv)
    from rua_r05 import run
    from rua_r06.read_pair import PlanReads
    args=run.arguments(rest)
    if not args.id.startswith('R06S'):
        raise ValueError('R06 trial identity required')
    return run.run(args,plan_read_mixin=PlanReads)


if __name__=='__main__':
    main(sys.argv[1:])

"""Named simulation backend for Monitor. No hardware or implicit defaults."""
import runpy
import sys
from rua_r06.__main__ import main as existing


def main(argv):
    routes={'openarm-space':'rua_r06m.autonomous',
            'openarm-continuation':'rua_r06m.continuation'}
    if not argv or argv[0] not in routes:
        return existing(argv)
    rest=argv[1:]
    if rest[:1]==['--']:rest=rest[1:]
    old=sys.argv
    try:
        module=routes[argv[0]]
        sys.argv=[module,*rest]
        return runpy.run_module(module,run_name='__main__')
    finally:
        sys.argv=old


if __name__=='__main__':
    main(sys.argv[1:])

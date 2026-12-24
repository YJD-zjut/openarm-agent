"""Named simulation backend for Monitor. No hardware or implicit defaults."""
import runpy
import sys
from rua_r06.__main__ import main as existing


def main(argv):
    if not argv or argv[0]!='openarm-space':
        return existing(argv)
    rest=argv[1:]
    if rest[:1]==['--']:rest=rest[1:]
    old=sys.argv
    try:
        module='rua_r06m.autonomous'
        sys.argv=[module,*rest]
        return runpy.run_module(module,run_name='__main__')
    finally:
        sys.argv=old


if __name__=='__main__':
    main(sys.argv[1:])

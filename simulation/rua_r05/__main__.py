"""One local simulation launch command over the existing body-specific runtimes.

Body backends retain their own tools, controllers, sensing and evidence rules.
This launcher performs no reset, server startup, model request or hardware access
until the explicitly selected backend's existing entry is executed.
"""
import argparse
import runpy
import sys

BACKENDS={
    'openarm-r08': 'rua_r08m.episode',
    'panda': 'rua_r05.run',
    'panda-signal': 'rua_r05.signal_trial',
    'panda-watch': 'rua_r05.matched_watch',
    'openarm': 'rua_r05m.openarm_trial',
    'openarm-layout': 'rua_r05m.new_task',
    'openarm-multi': 'rua_r05m.multi_task',
    'openarm-semantic': 'rua_r05m.semantic_trial',
    'openarm-body': 'rua_r05.openarm_body_trial',
    'openarm-views': 'rua_r05m.views_trial',
    'openarm-simple': 'rua_r05m.simple_framework',
    'openarm-placement': 'rua_r05m.b01_autonomous',
}

def select(argv):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('body',choices=BACKENDS)
    p.add_argument('backend_args',nargs=argparse.REMAINDER)
    args=p.parse_args(argv)
    rest=args.backend_args
    if rest[:1]==['--']:
        rest=rest[1:]
    return BACKENDS[args.body],rest

def main(argv=None):
    module,args=select(sys.argv[1:] if argv is None else argv)
    old=sys.argv
    try:
        sys.argv=[module,*args]
        runpy.run_module(module,run_name='__main__',alter_sys=(module=='rua_r08m.episode'))
    finally:
        sys.argv=old

if __name__=='__main__':
    main()

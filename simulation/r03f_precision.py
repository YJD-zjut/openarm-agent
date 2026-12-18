"""Fixed simulation probe setting, not a new motion criterion for the agent."""
from r02_motion_criteria import criteria

def probe_criteria(cmd):
    if set(cmd)!={'xyz','quat','until_support'} or cmd['until_support'] is not True:
        raise ValueError('only support descent')
    return criteria(dict(criteria(None),position_m=.001))

if __name__=='__main__':
    import sys
    from r03f_touch import run,Meter
    class Probe(Meter):
        worker_flags=('--fs-precision-375',)
    run(sys.argv[1],'paced',meter=Probe)

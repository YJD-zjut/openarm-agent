"""Developer-only paired target intervention. No changes to convergence or permission."""
from functools import partial
from r02_motion_criteria import criteria
from r03e_hold import LandingAware
from r03e_prefix import run,fixed

if __name__=='__main__':
    run('ES10',partial(fixed,reference='current_state',offset=criteria(None)['position_m']),
        paced=True,session=LandingAware)

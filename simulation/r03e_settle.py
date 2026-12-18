import sys
from r03e_hold import LandingAware
from r03e_prefix import run,fixed
from functools import partial
if __name__=='__main__':
    run(sys.argv[1],partial(fixed,reference='current_state'),paced=True,session=LandingAware)

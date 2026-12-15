from liveha import task,run,sys
from harness01.context import invoke
from harness01.live import attach
from harness01.delegate import Pool,enable
from agent import local
if __name__=='__main__':
    mode,k=sys.argv[1:]
    assert mode in ('HD','HF')
    t=task(mode,k)
    pool=Pool()
    enable(t,mode,pool)
    attach(t)
    try:run(k,experiment=t,model=lambda d:invoke(d,t.sim.run,local))
    finally:pool.clip.close()

import sys,casesha
import acquire19a
from collect18m import task,run
from route18j import Higher
if __name__=='__main__':
    mode,k=sys.argv[1:]
    t=task(mode,k)
    if mode=='HA':
        from harness01.live import attach
        attach(t)
    run(k,experiment=t)

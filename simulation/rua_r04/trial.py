import sys
from study import run
from rua_g2.service import Native
from rua_r04.live import Active
if __name__=='__main__':
    tag,key,goal=sys.argv[1:]
    print(run(tag,model=Native(16384),experiment=Active(key,goal),limit=None))

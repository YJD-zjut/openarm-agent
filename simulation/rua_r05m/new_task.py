"""New development layout, natural goal, no action sequence or target pose in policy."""
import sys
from rua_e.tasks import CASES,task
from rua_r05m.evidence import EvidenceView
from rua_r05m.client import MonitoredService
from study import run

FIXTURES = {
    'R05N01': ('蓝色方块',0,((.004,-.123,.25,'blue','box',(.05,.05,.05)),(.058,.05,.1,'yellow','box',(.078,.049,.052)))),
    'R05N02': ('绿色圆柱',0,((.014,-.119,0.,'green','cylinder',(.054,.053)),(.067,.048,.1,'red','box',(.05,.05,.05)))),
}

class NewTask(EvidenceView):
    def __init__(self, key='R05N01'):
        case=FIXTURES[key]
        if CASES.setdefault(key,case)!=case:raise ValueError('fixture collision')
        super().__init__('ordinary');self.key=key
    def setup(self):
        cfg,api,_,budget=super().setup()
        if self.key=='R05N02':
            # A development initial condition, before native initialization,
            # settling and collision checks. Never teleport a running robot.
            cfg['q0']=[0,0,0,1.57,0,0,0,.044,.044]*2
            cfg['q0'][15]=.20
        prompt=task(self.key,'hold')[1]+' 请报告抓持是否稳定；未实际观测到的过程可以说明不确定。'
        return cfg,api,prompt,budget
if __name__=='__main__':
    tag,port,*key=sys.argv[1:]
    print(run(tag,model=MonitoredService(262144,port=int(port),timeout=10,thinking=False,run_id=tag),experiment=NewTask(*key),effort='low',limit=None))

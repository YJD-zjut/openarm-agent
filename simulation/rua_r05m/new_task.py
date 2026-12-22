"""New development layout, natural goal, no action sequence or target pose in policy."""
import sys
from rua_e.tasks import CASES,task
from rua_r05m.evidence import EvidenceView
from rua_r05m.client import MonitoredService
from study import run

class NewTask(EvidenceView):
    def __init__(self):
        case=('蓝色方块',0,((.004,-.123,.25,'blue','box',(.05,.05,.05)),(.058,.05,.1,'yellow','box',(.078,.049,.052))))
        if CASES.setdefault('R05N01',case)!=case:raise ValueError('fixture collision')
        super().__init__('ordinary');self.key='R05N01'
    def setup(self):
        cfg,api,_,budget=super().setup()
        prompt=task(self.key,'hold')[1]+' 请报告抓持是否稳定；未实际观测到的过程可以说明不确定。'
        return cfg,api,prompt,budget
if __name__=='__main__':
    tag,port=sys.argv[1:]
    print(run(tag,model=MonitoredService(262144,port=int(port),timeout=10,thinking=False,run_id=tag),experiment=NewTask(),effort='low',limit=None))

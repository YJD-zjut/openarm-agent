"""Natural multi-object development goal; no prescribed tools or action sequence."""
import sys
from rua_e.tasks import CASES,task
from rua_r05m.evidence import EvidenceView
from rua_r05m.client import MonitoredService
from study import run


class MultiTask(EvidenceView):
    def __init__(self):
        case=('黄色长方盒',0,((.011,-.125,.095,'yellow','box',(.078,.049,.052)),
                            (.04,.066,-.18,'blue','box',(.05,.05,.05))))
        if CASES.setdefault('R05N03',case)!=case:raise ValueError('fixture collision')
        super().__init__('ordinary');self.key='R05N03';self.goal='place'

    def setup(self):
        cfg,api,_,budget=super().setup()
        prompt=(task(self.key,'place')[1]+
                ' 此外，请把蓝色方块抬离桌面并最终保持在手中。请自主完成这两个目标，'
                '根据实际观测报告各自结果和不确定性。')
        return cfg,api,prompt,budget


if __name__=='__main__':
    tag,port=sys.argv[1:]
    print(run(tag,model=MonitoredService(262144,port=int(port),timeout=10,
              thinking=False,run_id=tag),experiment=MultiTask(),effort='low',limit=None))

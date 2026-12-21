"""RB03: opt-in monitoring, same user intent for all three optical conditions."""
import sys
from rua_e.tasks import CASES, task
from rua_r04a.optional import OptionalCapture
from rua_r04a.free import Study, Service
from rua_r04a.close_contract import BoundClose
from study import run

def register():
    # Development fixture only. No effect on held-out layouts.
    case=('黄色长方盒',0,((.011,-.125,.095,'yellow','box',(.078,.049,.052)),
                        (.04,.066,-.18,'blue','box',(.05,)*3)))
    if CASES.setdefault('RB01',case)!=case:
        raise ValueError('fixture conflict')

class Direct(BoundClose,Study):
    """RA13D matched except for the schema of a manual close."""

class Temporal(OptionalCapture):
    def __init__(self,condition):
        register()
        super().__init__(condition)
        self.key='RB01'

    def setup(self):
        cfg,tools,_,budget=super().setup()
        prompt=task(self.key,self.goal)[1]+(
            '另外，请判断初始蓝色方块在这次操作开始后的第1至第5仿真秒内是否曾变色。'
            '请报告你实际看到的颜色和时刻；证据不足可以说明未知。')
        return cfg,tools,prompt,budget

if __name__=='__main__':
    tag,mode,gpu=sys.argv[1:]
    think=gpu!='3'
    exp=Temporal(mode) if think else Direct(mode)
    print(run(tag,model=Service(262144,port=18440+int(gpu),thinking=think,timeout=None),
              experiment=exp,effort='high' if think else 'low',limit=None))

"""A04. Require an evidence report, never a specific action or tool."""
import hashlib,json
from study import run
from rua_g2.service import Native
from rua_r04.live import Active
from rua_e.tasks import task


class Process(Active):
    def setup(self):
        cfg,tools,prompt,budget=super().setup()
        prompt+=' 另请记录整个运动过程中绿色目标的可见性变化，报告有证据的采样时段和缺失信息。'
        idx=task(self.key,self.goal)[2]
        self.digest=hashlib.sha256(json.dumps([cfg,idx,prompt],sort_keys=True).encode()).hexdigest()
        return cfg,tools,prompt,budget


if __name__=='__main__':
    print(run('R04M-A04',model=Native(16384),experiment=Process('E01','hold'),limit=None))

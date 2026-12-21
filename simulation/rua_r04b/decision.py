"""New isolated tasks with measured feedback. No hidden motion, prompts or truth labels."""
import sys
from rua_r04a.footprint import SupportProjection
from rua_r04b.anchor import Evidence
from rua_r04b.visibility import ViewChoice
from rua_r04b.trial import OptionalCapture,Service,run,task

class Policy(Evidence,ViewChoice,SupportProjection,OptionalCapture):
    system=OptionalCapture.system+(
        ' 右夹爪两滑块向外张开，读数增加表示打开。TCP局部轴在Base中的分量随手姿态变化。'
        ' 手指接触是采样事实，不保证承载。停止的复合运动可能只做了一部分。')

    def setup(self):
        cfg,api,prompt,budget=super().setup()
        if self.condition!='ordinary':
            prompt=task(self.key,self.goal)[1]+(
                '另请报告从开始至首次提离完成这段时间内，最初蓝色方块的外观有无变化，'
                '包括中途变化及实际证据的时刻。未看到的部分可保留未知。')
        return cfg,api,prompt,budget

    def call(self,s,n,a,ev):
        r=super().call(s,n,a,ev)
        if 'body_measurement' in r:
            r=dict(r,finger_slides_m=s.d.qpos[16:18].tolist(),
                   slide_limits_m=s.m.jnt_range[16:18].tolist())
        if r.get('reason')=='wrist_visibility' and r.get('wrist_evidence'):
            r['wrist_evidence']['descent_started']=False
        return r

if __name__=='__main__':
    tag,mode,gpu=sys.argv[1:]
    think=gpu=='2'
    print(run(tag,model=Service(262144,port=18640+int(gpu),thinking=think,timeout=None),
              experiment=Policy(mode),effort='high' if think else 'low',limit=None))

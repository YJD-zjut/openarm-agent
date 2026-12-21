"""Non-holdout cross-layout probes. Explicit task intent, no prescribed strategy."""
import sys
from rua_r04b.hinge import DelayedAnchor
from rua_r04b.decision import Policy,run,Service,task

class Diverse(DelayedAnchor,Policy):
    def __init__(self,key):
        if key not in ('E01','E03'):raise ValueError('unregistered')
        super().__init__('ordinary')
        self.key=key

    def setup(self):
        cfg,api,goal,budget=super().setup()
        assert cfg==task(self.key,'hold')[0] and budget is None
        if self.key=='E03':
            goal+=' 另外请说明在提起途中蓝色方块相对右手的位置有无改变，区分实际观察和推测。无法确定可以直说。'
        return cfg,api,goal,budget

if __name__=='__main__':
    tag,key,gpu=sys.argv[1:]
    if tag=='check':
        from model import make
        from types import SimpleNamespace
        from rua_r04.open_worker_thinking import Progress
        for key in ('E01','E03'):
            exp=Diverse(key)
            cfg,api,goal,_=exp.setup()
            assert make(cfg).nq>0
            assert 'compare_motion_interval' in {x['function']['name'] for x in exp.tools_for(SimpleNamespace(ops=[]),api)}
            print(cfg['case'],goal)
        scores=object()
        for n in (0,1,255,256):
            assert Progress(0,30)(SimpleNamespace(shape=(1,30+n)),scores) is scores
    else:
        print(run(tag,model=Service(262144,port=18840+int(gpu),thinking=False,timeout=None),
                  experiment=Diverse(key),effort='low',limit=None))

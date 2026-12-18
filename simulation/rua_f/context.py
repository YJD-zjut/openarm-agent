"""Explicit measurement and argument scope; no task decisions or truth."""
import sys
from backend import put
from rua_e.tasks import task
from rua_f.autonomy import Policy,infer,run


class Context(Policy):
    system=Policy.system+(' 这是12次回复的实验（含终答），每次输出上限512 token。'
        '坐标和数值是测量，未知量不可默认为零。可直接调用工具，无需在回复中展开计算。'
        'snapshot_id指相机快照，操作后旧图仅可回看；状态查询不产生图像。'
        '表面rgb依次为红、绿、蓝通道；index仅在同一相机和快照内有效。')

    def setup(self):
        cfg,api,prompt,budget=super().setup()
        for t in api:
            f=t['function']
            if f['name']=='execute_robot_action':
                f['description']+=' 每次均需assessment对象，含holding_state和reason。'
            if f['name']=='place_on_support':
                f['description']+=' 复合执行含搬运、下放、释放、撤手。目标xy为桌面Base坐标，无需提供z。'
        return cfg,api,prompt,budget

    def call(self,s,n,a,ev):
        r=super().call(s,n,a,ev)
        if n in ('get_robot_state','execute_robot_action','execute_grasp_attempt','place_on_support'):
            r['current_camera_snapshot_id']=s.snap or None
        return r


class Reserved(Context):
    """Only for post-freeze E06. Keep E's exclusion in place for development."""
    def __init__(self):
        super().__init__('E03','place')
        self.key='E06'


if __name__=='__main__':
    tag,key,goal=sys.argv[1:]
    episode=Reserved() if (tag,key,goal)==('FM-H01','E06','place') else Context(key,goal)
    print(run(tag,model=infer,experiment=episode,limit=512))

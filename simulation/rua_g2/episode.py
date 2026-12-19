"""Opt-in local simulation candidate. No implicit call to a model or hardware."""
from agent import spec
from rua_g.queries import RegionQueries
from rua_g2.body import Bound
from study import run


class General(RegionQueries):
    sim_class = Bound
    writes = RegionQueries.writes | {'execute_pose'}

    def failure(self,out):
        if isinstance(out,dict) and out.get('profile')==self.profile and out.get('error') in (
                'delivery_unknown','accounting_error'):
            return out['error']
        return super().failure(out)

    def setup(self):
        cfg,tools,task,budget = super().setup()
        txt = dict(type='string')
        integer = dict(type='integer',minimum=0)
        vec = dict(type='array',items=dict(type='number'),minItems=3,maxItems=3)
        for tool in tools:
            f = tool['function']
            if f['name']=='execute_robot_action':
                f['parameters']['properties']['contact_ref'] = txt
                f['description'] += ' 独立close须当前snapshot_id及select_contact返回的contact_ref，无须试算抓取。'
        tools.extend([
            spec('visible_regions','只读。当前快照、相机与像素框[左,上,右,下)，GrabCut可见前景、深度、AABB、OBB。非完整物体或许可。',
                 dict(snapshot_id=txt,camera=dict(type='string',enum=['d415','d435']),
                      box=dict(type='array',items=integer,minItems=4,maxItems=4)),
                 ['snapshot_id','camera','box']),
            spec('select_contact','只读。按当前快照选像素[x,y]（可声明所在框[左,上,右,下)，仅选点有效），'
                 '可提供物体中心假设Base米，或单用顶面index假设直立盒。闭合需中心假设及独立核验，引用不授权。',
                 dict(snapshot_id=txt,camera=dict(type='string',enum=['d415','d435']),
                      pixel=dict(type='array',items=integer,minItems=2,maxItems=2),index=integer,
                      box=dict(type='array',items=integer,minItems=4,maxItems=4),center_base_m=vec),
                 ['snapshot_id','camera']),
            spec('plan_center','只读，规划右手夹持中心Base米（TCP偏移来自URDF估计）。可选TCP Y闭合轴，'
                 '指定Y后可加垂直的TCP Z接近轴，均为Base方向。不自动抓取。可行时给出plan_id。',
                 dict(snapshot_id=txt,center_base_m=vec,closing_base=vec,approach_base=vec),
                 ['snapshot_id','center_base_m']),
            spec('execute_pose','按当前plan_id移动，保持夹爪指令。after_operation填当前操作号。无自动闭合或后继。',
                 dict(snapshot_id=txt,plan_id=txt,after_operation=integer,
                      holding_state=dict(type='string',enum=['empty','holding','candidate','unknown'])),
                 ['snapshot_id','plan_id','after_operation','holding_state'])])
        return cfg,tools,task,budget

    def call(self,s,n,a,ev):
        if n=='visible_regions':
            s.current(a['snapshot_id'])
            obs=s.cameras_by_id[s.snap,a['camera']]
            r=obs.region_evidence(a['box'],s.snap)
            return dict(source=r['source'],box=a['box'],regions=r['regions'],backend=r['backend'])
        if n=='select_contact':
            return s.select(**a)
        if n=='plan_center':
            return s.plan_center(**a)
        if n=='execute_pose':
            r = s.dispatch(n,**a)
            return {k:v for k,v in r.items() if k not in ('actual_before','actual_after')}
        return super().call(s,n,a,ev)


def execute(tag,case,goal,model):
    return run(tag,model=model,experiment=General(case,goal),limit=None)

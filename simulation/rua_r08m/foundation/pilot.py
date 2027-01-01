"""Foundation native entry, isolated OpenArm. The parked baseline is unchanged."""
from copy import deepcopy
from jsonschema import validate
from r04a_arguments import validate_call
from backend import SCHEMA
from agent import spec
from rua_r05m.placement_preview import geometry
from rua_r08m.west import Historical
from rua_r08m.episode import main as run_tasks
from .native import Native
from .signals import recall
from .grip import finger_limits
from .path import RouteAPI, Routed
from .upstream import library


# assessment belongs to a decision to act. IK has no use for a guessed answer.
# Keep the same body fields and validation if the caller supplies it.
QUERY=deepcopy(SCHEMA)
QUERY['required']=['action','frame','translation_m','rotation_vector_rad']
QUERY['properties']['action']['enum']=['move_relative']
QUERY['properties'].pop('gripper_command')


class NativeMotion:
    on_progress=None

    def check_motion(self,**args):
        validate(args,QUERY)
        T,_=self._relative_kinematics(args)
        return dict(feasible=True,goal_tcp=T.tolist(),executed=False)

    def _integrate(self):
        # Like Live._integrate, observe the previous, already guarded state.
        # Some controllers consume a multi-step dwell in one call to step(n).
        # Do not split that call: it may also drain a controller queue.
        if self.on_progress is not None and getattr(self,'sample_settling',False):
            self.on_progress()
        super()._integrate()

    def step(self,n):
        super().step(n)
        if n and self.on_progress is not None:
            self.on_progress()


class Body(NativeMotion,Routed,Historical.sim_class):
    """Original research body kept for matched comparisons."""


class Pilot(RouteAPI,Historical):
    sim_class=Body
    initial_feedback='live'
    initial_context='index'
    system=(Historical.system
        .replace('手指接触是采样事实，不保证承载。','')
        .replace('当前测量来自仿真，指接触不表明承重。','')
        .replace('右夹爪两滑块向外张开，读数增加表示打开。','')
        +' 当前使用模拟编码器、单侧夹爪位置与视觉。单滑块越大越开，仿真闭合指令12 mm，张开44 mm。'
         'Base +Z 朝上，TCP +Z 随手姿态改变。没有力和指尖触觉读数。'
         '运动期间可产生独立的未派发草案 uncommitted。按返回后的证据自由决定下一步或结束。'
         'feedback_during 是运动中图像，feedback_end 是返回后图像。两者均非动作 snapshot_id。旧图和工具结果可按索引回看。'
         ' wrist_gap 是腕部深度在两指之间名义包围盒的可见点数、离指内平面的间距与桌面高度估计。'
         '假设双指对称；边缘自体、杂物、桌面可计入，遮挡可无点。滑块变化包含指令响应，均非抓持或滑脱判定。')

    def setup(self):
        cfg,tools,task,limit=super().setup()
        tools=deepcopy(tools)
        for v in tools:
            f=v['function']
            if f['name']=='check_motion':
                f['parameters']['required']=list(QUERY['required'])
                f['parameters']['properties'].pop('gripper_command',None)
                f['description']+=' 纯试算无需提交 assessment，不产生授权或后续指令。'
            if f['name']=='body_geometry':
                f['description']='只读当前夹爪单滑块、TCP轴、重力方向和原开闭指令的模型几何，不报告物体适配或夹持结论。'
            if f['name']=='execution_state':
                f['description']='只读执行锁、快照时效与身体状态。没有触觉或持物真值。'
        string=dict(type='string')
        tools.extend([
            spec('feedback_settings','可选。动中看图 visual、构思工具 live、只留原图 samples、只看结果 end、关闭额外反馈 off。旧资料按索引 index 或全量 full。',dict(
                motion=dict(type='string',enum=['visual','live','samples','end','off']),
                history=dict(type='string',enum=['index','full']))),
            spec('review_feedback','只读运动反馈原图。可选像素 [x,y] 列表反投影至 Base 米，不产生动作快照。',
                 dict(evidence_id=string,camera=dict(type='string',enum=['d415','d435']),
                      pixels=dict(type='array',items=dict(type='array',minItems=2,maxItems=2,
                                                         items=dict(type='integer',minimum=0)))),
                 ['evidence_id','camera']),
            spec('full_receipt','按 full_receipt 或调用编号回看本会话原始工具结果，无动作权限。',
                dict(call_id=string),['call_id'])])
        return cfg,tools,task,limit

    def validate_arguments(self,sim,name,args,tools):
        if name=='check_motion':
            return validate_call(name,args,tools,QUERY)
        return super().validate_arguments(sim,name,args,tools)

    def open_native(self,s,model,events):
        finger_limits()  # Load the nominal robot mesh before controller ownership.
        self.runtime=getattr(self,'runtime_class',Native)(s,self,model,events)
        return self.runtime

    def call(self,s,name,args,events):
        if name=='feedback_settings':
            self.runtime.mode=args.get('motion',self.runtime.mode)
            self.runtime.window=args.get('history',self.runtime.window)
            return dict(motion=self.runtime.mode,history=self.runtime.window,executed=False)
        if name=='review_feedback':
            try:
                return recall(s.run,**args)
            except (ValueError,KeyError,OSError,TypeError) as error:
                return dict(error=type(error).__name__,reason='feedback_unavailable',executed=False)
        if name=='full_receipt':
            old=self.runtime.receipts.get(args['call_id'])
            if old is None:
                return dict(error='no_prior_receipt',executed=False)
            record=dict(historical=True,receipt=old,executed=False,action_snapshot=False)
            request=getattr(self.runtime,'issued',{}).get(args['call_id'])
            if request is not None:
                record['issued']=request
            return record
        value=super().call(s,name,args,events)
        # The same known table and robot geometry for every normal photograph.
        # Availability of this description must not encode a private binding.
        if name=='get_robot_snapshot' and value.get('snapshot_id') and 'placement_geometry' not in value:
            value=dict(value,placement_geometry=geometry(s))
        return value

    def images_for(self,s,n,a,result):
        images=result.pop('_feedback_images',[])
        if n=='review_feedback':
            return result.pop('_images',[])
        return super().images_for(s,n,a,result)+images


def main(factory=Pilot):
    # Shared rua_r08f forwards the native backend arguments, unchanged.
    import argparse
    parser=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    parser.add_argument('--lowering',choices=('original','encoder-ruckig'),default='original')
    parser.add_argument('--observations',choices=('midpoint','stream'),default='midpoint')
    parser.add_argument('--feedback',choices=('off','samples','visual','live','end','serial'))
    parser.add_argument('--history',choices=('index','full','compact'))
    opts,rest=parser.parse_known_args()
    if (opts.lowering=='original' and opts.observations=='midpoint'
            and opts.feedback is None and opts.history is None):
        return run_tasks(factory,argv=rest)
    from .profile import configure
    cls=configure(factory,**vars(opts))
    if opts.lowering=='encoder-ruckig':
        from .retime import load
        load()
    return run_tasks(cls,argv=rest)


if __name__=='__main__':
    library()
    main(Pilot)

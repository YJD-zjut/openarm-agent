"""Independent serial OpenArm experiment. Shared agent loop, no scoring inputs."""
import sys
import json
import subprocess
import numpy as np
from general09 import Body
from study import run, spec, put
from rua_perception.embodied import Feedback, BodySensors, infer
from rua_perception.professional import delegate
from rua_e.tasks import task, HOLDOUT
from rua_e.evidence import region, state


class Scene(BodySensors,Body):
    def get_robot_snapshot(self):
        r=super().get_robot_snapshot()
        sid=self.snap
        self.__dict__.setdefault('surfaces',{})[sid]=self.views
        # Preserve contact flags separately from the geometric observation.
        self.__dict__.setdefault('samples',{})[sid]=self.measured()
        return r


class Trial(Feedback):
    sim_class=Scene
    system=Feedback.system+' 表面列表是当前图像中水平顶面估计，可能缺漏或有遮挡。工具内部动作和接触状态不能证明目标成功。'
    def __init__(self,key,goal):
        if key in HOLDOUT:
            raise ValueError('reserved')
        super().__init__(key)
        self.goal=goal

    def setup(self):
        cfg,prompt,_,self.digest=task(self.key,self.goal)
        # Retain direct motions, state, gripper, placement, segment and frame queries.
        _,api,_,budget=Feedback('S01').setup()
        txt=dict(type='string')
        camera=dict(type='string',enum=['d415','d435'])
        xy=dict(type='array',items=dict(type='number'),minItems=2,maxItems=2)
        api[2]=spec('inspect_scene','读取当前快照两相机可见顶面列表。')
        api[3]=spec('prepare_grasp_preview','按当前快照、相机及顶面列表零基index试算抓取，不执行。可选destination为Base放置xy米。适用于直立平顶46–75mm高、可见夹宽36–78mm。返回多个独立preview_id。',
                    dict(snapshot_id=txt,view=camera,index=dict(type='integer',minimum=0),destination=xy),
                    ['snapshot_id','view','index'])
        for tool in api:
            f=tool['function']
            if f['name']=='place_on_support':
                f['description']='持物时按最新快照搬至Base桌面xy米，检查支撑后释放并撤离。'
            if f['name']=='get_robot_snapshot':
                f['description']+=' 返回每台相机表面列表，rgb为中值，uv为像素，top为Base顶面中心米，span为可见宽度米。'
        api.append(spec('sample_evidence','按快照查同步身体、接触、可选像素xy的表面位置及相对TCP位移，或用box=[左,上,右,下]请求GrabCut前景与顶面对应。历史快照不代表当前。',
                        dict(snapshot_id=txt,camera=camera,pixel=dict(type='array',items=dict(type='integer'),minItems=2,maxItems=2),
                             box=dict(type='array',items=dict(type='integer'),minItems=4,maxItems=4)),
                        ['snapshot_id','camera']))
        return cfg,api,prompt,budget

    def begin(self,s,h,e):
        put(s.run/'registration.json',dict(config_sha=self.digest,task=h[-1]['content'],
            code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
            model='Qwen3.5-4B 851bf6e8 greedy native21 query_tiles',budget=getattr(self, 'policy_budget', '12 responses, 512 output, 16384 context'),
            scoring='blind to policy; tasks.grade by object; window04 terminal follow separately'))
        return h

    def call(self,s,n,a,ev):
        if n=='prepare_grasp_preview':
            return s.preview(**a)
        if n=='inspect_scene':
            if not s.snap:
                raise ValueError('snapshot required')
            return dict(snapshot_id=s.snap,surfaces=s.views)
        if n=='sample_evidence':
            sid,cam=a['snapshot_id'],a['camera']
            obs=s.cameras_by_id[sid,cam]
            out=state(s.memory,sid,cam,s.snap or 'expired',a.get('pixel'))
            out['contact_sample']=s.samples[sid]
            if 'box' in a:
                seg=obs.segment_region(a['box'])
                out['foreground']=[region(s.memory,obs,x['mask'],s.snap or 'expired',s.surfaces[sid][cam])
                                   for x in seg['instances']]
            return out
        if n=='segment':
            if not s.snap:
                raise ValueError('fresh snapshot required')
            cam=a['camera']
            obs=s.cameras_by_id[s.snap,cam]
            out,_=delegate(obs,a['queries'],s.run/f'segment-{len(ev["calls"])}',
                           local=getattr(self,'local_clip',None),
                           link=lambda mask:region(s.memory,obs,mask,s.snap,s.views[cam]))
            return out
        if n=='get_robot_snapshot':
            r=s.get_robot_snapshot()
            ev['observations'].append(dict(snapshot_id=s.snap,after_operation=len(s.ops)))
            return dict(snapshot_id=s.snap,operation_number=len(s.ops),surfaces=s.views,
                        slide_m=r['slide_m'],tcp_pose=r['tcp_pose'],body_measurement=s.samples[s.snap])
        return super().call(s,n,a,ev)

if __name__=='__main__':
    case,goal=sys.argv[1].split('-')
    folder=run('EM-'+sys.argv[1],model=infer,experiment=Trial(case,goal),limit=512)
    print(folder.name)

"""Frozen serial contrasts. Every physical decision stays with the policy."""
import sys
from rua_e.episode import Trial,run,infer,spec,put,json
from rua_e.explicit import position


class Named(Trial):
    def call(self,s,n,a,ev):
        r=super().call(s,n,a,ev)
        if 'tcp_pose' in r:
            return dict(tcp_position_base_m=position(r['tcp_pose']),**r)
        return r


class Look(Named):
    def setup(self):
        cfg,api,_,budget=super().setup()
        api=[f for f in api if f['function']['name'] not in
             ('place_on_support','prepare_grasp_preview','execute_grasp_attempt')]
        api.append(spec('project_points','将自己选择的Base三维点(米)投影到指定快照，画内不一定可见。无运动。',
            dict(snapshot_id=dict(type='string'),camera=dict(type='string',enum=['d415','d435']),
                 points_m=dict(type='array',minItems=1,items=dict(type='array',minItems=3,maxItems=3,
                               items=dict(type='number')))),['snapshot_id','camera','points_m']))
        text=('请判断右腕相机能否清楚看到桌面绿色圆柱顶面，报告依据和顶面在Base中的位置估计。'
              '如有必要可自主改善观察。不接触桌面或物体，不操作夹爪。不确定可停止。')
        return cfg,api,text,budget

    def begin(self,s,h,e):
        super().begin(s,h,e)
        path=s.run/'registration.json'
        meta=json.loads(path.read_text())
        meta.update(scoring='noncontact wrist visibility before and after, task text supersedes layout goal',
                    layout_only=s.cfg['case'])
        put(path,meta)
        return h

    def call(self,s,n,a,ev):
        if n=='project_points':
            sid=a['snapshot_id']
            obs=s.cameras_by_id[sid,a['camera']]
            r=obs.project_evidence(obs,a['points_m'])
            r.pop('source')
            return dict(**r,points_source='caller',historical=sid!=s.snap)
        if n=='execute_robot_action' and a.get('action')!='move_relative':
            return dict(dispatched=False,reason='observation task excludes gripper')
        return super().call(s,n,a,ev)


if __name__=='__main__':
    key=sys.argv[1]
    cls,layout,goal={'A05':(Named,'E03','place'),'V02':(Look,'E01','hold')}[key]
    print(run('EM-'+key,model=infer,experiment=cls(layout,goal),limit=512))

"""Developer-only paired posture and release controls using S01 and OpenArm guards."""
import sys
import numpy as np
from scipy.spatial.transform import Rotation
from backend import fk,put
from rua_g2.body import OFFSET
from rua_r04a.free import Study
from timing04 import follow


def witness(loaded):
    e=Study('constant')
    cfg,api,_,_=e.setup()
    s=e.sim_class(cfg)
    e.started(s)
    print('loaded' if loaded else 'empty',s.run.name)
    ev=dict(observations=[],calls=[],search=[])
    def call(n,**args):
        before=(s.d.time,len(s.ops))
        e.validate_arguments(s,n,args,e.tools_for(s,api))
        r=e.call(s,n,args,ev)
        ev['calls'].append(dict(tool=n,args=args,result=r,before=before,after=(s.d.time,len(s.ops))))
        put(s.run/'developer.json',ev)
        print(n,before,s.d.time,len(s.ops),r.get('status'),r.get('reason'),r.get('error'))
        if s.locked or e.unknown(r):raise RuntimeError('halt')
        return r
    def snap():
        return call('get_robot_snapshot')['snapshot_id']
    try:
        sid=snap()
        call('watch_camera',views=['d415','d435'])
        if loaded:
            opt=call('prepare_grasp_preview',snapshot_id=sid,view='d415',index=1)['options'][0]
            assert call('execute_grasp_attempt',preview_id=opt['preview_id'],after_operation=0)['status']=='completed'
            sid=snap()
        T=fk(s.d).copy()
        R=Rotation.from_rotvec([0,0,.06]).as_matrix()@T[:3,:3]
        c=T[:3,3]+T[:3,:3]@OFFSET+np.array([-.005,0.,.005])
        plan=call('plan_center',snapshot_id=sid,center_base_m=c.tolist(),closing_base=R[:,1].tolist(),approach_base=R[:,2].tolist())
        if not plan.get('dispatchable'):
            print('not dispatchable',plan)
            return
        r=call('execute_pose',snapshot_id=sid,plan_id=plan['plan_id'],after_operation=len(s.ops),holding_state='holding' if loaded else 'empty')
        if r.get('status')!='completed':return
        actual=fk(s.d).copy()
        put(s.run/'pose_result.json',dict(before=T.tolist(),after=actual.tolist(),center=c.tolist(),rotation=R.tolist(),
            residual_m=float(np.linalg.norm(actual[:3,3]+actual[:3,:3]@OFFSET-c)),
            residual_rad=float(Rotation.from_matrix(actual[:3,:3]@R.T).magnitude())))
        sid=snap()
        if loaded:
            before=(s.d.time,s.d.qpos.copy(),s.d.ctrl.copy())
            r=call('execute_robot_action',snapshot_id=sid,action='gripper',gripper_command='release',
                   assessment=dict(holding_state='holding',reason='developer release interlock control'),
                   after_operation=len(s.ops))
            assert r.get('reason')=='release_interlock' and before[0]==s.d.time
            assert np.array_equal(before[1],s.d.qpos) and np.array_equal(before[2],s.d.ctrl)
            sid=snap()
            r=call('place_on_support',snapshot_id=sid,x_m=cfg['zone'][0],y_m=cfg['zone'][1],after_operation=len(s.ops))
            if r.get('status')!='completed':return
            snap()
        s.stream=None
        follow(s)
    finally:
        s.close()

if __name__=='__main__':
    assert sys.argv[1] in ('empty','loaded')
    witness(sys.argv[1]=='loaded')

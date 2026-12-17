"""S03 deterministic maintenance candidate. Raw dispatches remain individually guarded."""
import sys,json
from r02_fixed import Body,Local
from r01_a11 import pins

def run(mode):
    if mode not in ('zero_increment','pose_target'):raise ValueError(mode)
    pins()
    a=Body(dict(fixture14=4102,initial=0))
    try:
        s=Local(a,'S5')
        try:
            s.source='deterministic'
            r=s.actor('prefix','move',dict(frame='world',xyz_m=[.076,-.09,.20],yaw_world_rad=0))
            if r['status']!='motion_completed':raise RuntimeError(r)
            for i in range(2):
                cmd={'grip':-1} if mode=='zero_increment' else dict(r['resolved'],hold_steps=12)
                start=int(a.data['steps'])
                before={k:a.data[k].tolist() for k in ('eef','quat','jaw','measured_qvel')}
                ex=s.log.id+'/maintenance-'+str(i)
                proof=a.dispatch_checked(ex,cmd,start)
                after={k:a.data[k].tolist() for k in before}
                row=dict(mode=mode,execution=ex,cmd=cmd,start=start,end=int(a.data['steps']),before=before,after=after,proof=proof,error=str(a.data['error']))
                s.event('deterministic_maintenance',**row)
                print(json.dumps(row),flush=True)
                if row['error'] or proof['status']!='segment_finished':break
        finally:s.close()
    finally:a.close()
if __name__=='__main__':run(sys.argv[1])

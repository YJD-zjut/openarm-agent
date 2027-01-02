"""Optional R02 simulation clock. No control or evaluator reads."""
import json
import time
import numpy as np

class Clock:
    def __init__(self, out, mode, *, capture_step=16):
        self.capture_step=capture_step
        if mode not in ('D0','D1','D2'):
            raise ValueError('clock mode')
        self.out, self.mode = out, mode
        self.origin = None
        self.previous = None

    def packet_name(self,count):
        return "tap.npz"

    def before(self, count, sim, action):
        if self.origin is None:
            self.origin = (sim, time.monotonic_ns())
        start, wall = self.origin
        due = wall + round((sim-start)*1e9)
        if self.mode != 'D0':
            time.sleep(max(0,(due-time.monotonic_ns())/1e9))
        self.record('input',count+1,sim,due_ns=due,u=action.tolist())

    def record(self,kind,step,sim,**fields):
        with (self.out/'clock.jsonl').open('a') as f:
            print(json.dumps(dict(kind=kind,step=step,sim=sim,ns=time.monotonic_ns(),**fields)),file=f)

    def after(self,count,obs,state,cu,sim):
        stamp=time.monotonic_ns()
        pos=state['eef'].copy()
        t=state['time']
        self.record('sample',count,t,eef=pos.tolist(),jaw=state['jaw'].tolist())
        if count==self.capture_step:
            prior,pt=self.previous
            fields=dict(state,capture_ns=stamp,step=count,velocity=(pos-prior)/(t-pt))
            for name in ('agentview','robot0_eye_in_hand'):
                fields[name]=obs[name+'_image'][::-1]
                fields[name+'_z']=cu.get_real_depth_map(sim,obs[name+'_depth'][::-1].squeeze())
                fields[name+'_T']=cu.get_camera_extrinsic_matrix(sim,name)
                fields[name+'_K']=cu.get_camera_intrinsic_matrix(sim,name,384,384)
            tmp=self.out/'tap.tmp.npz'
            save=np.savez_compressed if getattr(self,'compress_packets',False) else np.savez
            save(tmp,**fields)
            tmp.rename(self.out/self.packet_name(count))
            self.record('publish',count,t)
        self.previous=pos,t

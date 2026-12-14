"""Deterministic D31 matched-prefix feasibility diagnostic only."""
from bridge11 import Arm, HERE, np, json
from limits13 import preflight
import sys
class Body(Arm):
    scene_inliers17=True
    def guard(self,points):
        preflight(self.data['eef'],points,float(self.data['base_z']),float(self.data['surface']))
        if self.locked or self.carry is None or self.gap()<.003:raise ValueError('no_load_estimate')
    def transfer(self,points):
        self.guard(points)
        for x in points:
            self.go(x,self.carry[1])
            if self.gap()<.003:raise ValueError('loss_suspected')
def probe():
    s=Body(dict(initial=31,suite12='D'))
    z=dict(run=s.run.name)
    try:
        s.observe()
        item=s.measure('agentview','butter',[225,470,285,540],s.snap)
        s.grasp(s.preview(item['id'])['options'][1]['preview_id'])
        s.observe()
        t=s.measure('agentview','basket',[670,400,910,640],s.snap)
        z.update(before=s.state(),target=t)
        try:s.placement(t['id'])
        except ValueError as e:z['blocked']=str(e)
        else:raise RuntimeError('expected blocked')
        p=s.data['eef'].copy()
        q=np.r_[np.array(t['center_xy_m'])+s.carry[0],t['high_m']+.102]
        z['length']=float(np.linalg.norm(q-p))
        via=[np.r_[p[:2],q[2]],np.r_[(p[:2]+q[:2])/2,q[2]]]
        z['via']=[x.tolist() for x in via]
        s.transfer(via)
        z['mid']=s.state()
        s.place(t['id'])
        z['done']=True
    except ValueError as e:z['error']=str(e)
    finally:
        z['end']=s.state()
        s.close()
        with open('runs/probe17c.jsonl','a') as f:print(json.dumps(z),file=f)
        print(z)
if __name__=='__main__':probe()

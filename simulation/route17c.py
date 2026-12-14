"""Panda simulator only, optional held transit. No access to object truth."""
from probe17c import Body
from trial11 import PandaTask
from limits13 import preflight
import numpy as np,json

class Route(Body):
    auto=False
    explicit=()
    def path(self,key):
        center,high,_=self.items[key]
        delta,q=self.carry
        x=np.r_[center+delta,high+.037]
        up=np.array([0.,0.,.065])
        start=self.data['eef']
        end=x+up
        via=[np.asarray(v,float) for v in self.explicit]
        if self.auto and np.linalg.norm(end-start)>.5:
            z=max(start[2],end[2])
            via=[np.r_[start[:2],z],np.r_[(start[:2]+end[:2])/2,z]]
        self.guard(via+[end,x,end])
        if len(via)>2 or any(v[2]<start[2]-1e-6 for v in via):
            raise ValueError('invalid_transit_height_or_count')
        return x,q,up,via
    def placement(self,key):
        return self.path(key)[:3]
    def place(self,key):
        x,q,up,via=self.path(key)
        with (self.run/'route.jsonl').open('a') as f:
            print(json.dumps(dict(op=self.ops,start=self.data['eef'].tolist(),via=[v.tolist() for v in via],end=(x+up).tolist())),file=f)
        self.transfer(via)
        self.guard([x+up,x,x+up])
        self.go(x+up,q)
        if self.gap()<.003:raise ValueError('loss_suspected')
        self.go(x,q)
        self.grip(-1)
        self.carry=None
        self.go(x+up,q)

class Auto(Route):
    auto=True

class ViaTask(PandaTask):
    sim_class=Route
    def setup(self):
        cfg,api,t,b=super().setup()
        f=next(x['function'] for x in api if x['function']['name']=='place_on_support')
        f['parameters']['properties']['via_world_m']=dict(type='array',maxItems=2,items=dict(type='array',minItems=3,maxItems=3,items=dict(type='number')),description='可选的持物中间点列表。世界系绝对[x,y,z]米，保持抓取姿态和夹持，z不低于当前末端。每段最多0.5米。经过中间点后按原目标接近、释放、撤离。')
        return cfg,api,t,b
    def call(self,s,n,a,e):
        s.explicit=a.get('via_world_m',[]) if n=='place_on_support' else ()
        try:return super().call(s,n,a,e)
        finally:s.explicit=()

class Planned(PandaTask):
    sim_class=Auto

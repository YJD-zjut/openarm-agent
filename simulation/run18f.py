from loop18e import *
from segment18e import Segment
from fixtures18f import cases
class Review(Table):
    sim_class=Segment
    def __init__(self,mode,key):
        num,t,_=cases[key]
        root=R/(mode+'18f');root.mkdir(exist_ok=True)
        super().__init__(root,key,dict(initial=0,fixture14=num),t.split('/')[1].replace('_',' ')+'. Release, withdraw and verify the result.',None)
        self.mode=mode
    def call(self,s,n,a,e):
        z=super().call(s,n,a,e)
        if n=='get_robot_snapshot' and s.carry is not None and not (self.slot/'trigger.json').exists():
            (self.slot/'trigger.json').write_text(json.dumps(dict(turn=len(e['requests'])-1,step=z['steps'])))
        return z
def base(k):run(k,experiment=Review('Q',k))
if __name__=='__main__':
    for k in sys.argv[1:] or original:base(k)

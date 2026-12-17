import sys,time,json,io,base64
from PIL import Image
from r02_s_session import Candidate
from r02_fixed import Body
from r01_a11 import pins,trial,TASK,point
from r01_short import tool
from r01_a11_score import evaluate
from r02_detail import capture
from r02e_hand import relation

class Spatial(Candidate):
    spatial_reads=True
    extra=None
    @property
    def model_tools(self):
        out=super().model_tools
        params=out[-2]['function']['parameters']
        assert 'camera' in params['properties']
        return out+[tool('hand_geometry','Measured grip site frame, jaw axis and current palm/finger bounds in metres.',{},[]),
          tool('hand_relation','Query current hand geometry and distances to one visible surface pixel; not object center.',params['properties'],params['required']),
          tool('detail','Request a native high resolution crop about one current pixel.',params['properties'],params['required'])]
    def actor(self,cid,name,a):
        if name not in ('hand_geometry','hand_relation','detail'):return super().actor(cid,name,a)
        if self.unknown or cid in self.seen or self.log.inflight:raise RuntimeError('invalid read')
        self.seen.add(cid)
        state=self.current()
        ref=self.log.decide(self.log.obs,self.source,dict(call_id=cid,name=name,args=a,state_id=state['id']))
        try:
            if name=='detail':
                r,tile=capture(self,a)
                buf=io.BytesIO()
                Image.fromarray(tile).save(buf,format='PNG')
                self.extra=dict(role='user',content=[dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()))])
            else:
                h=json.loads(str(self.arm.data['hand']))
                if h['time']!=state['time']:raise RuntimeError('clock mismatch')
                r=dict(status='read',hand=h,gap_m=state['gap_m'])
                if name=='hand_relation':
                    q=point(self,a)
                    r.update(surface=q,relation=relation(h,q['world_m']))
                elif a:raise ValueError('unexpected arguments')
        except ValueError as exc:r=dict(status='not_started',reason=str(exc))
        self.event('spatial',decision=ref,result=r)
        return self.feedback(cid,r)

def run(i,extra=''):
    pins()
    b=Body(dict(fixture14=i,initial=0,r02_hand=True))
    try:
        s=Spatial(b,'S5')
        try:
            trial(s,TASK['K1']+extra,time.monotonic()+900)
            evaluate(s,'K1',time.monotonic()+120)
        finally:s.close()
    finally:b.close()
if __name__=='__main__':run(int(sys.argv[1]))

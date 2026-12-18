"""D37. Attach current depth evidence to the exact image pair; no execution policy."""
import json,time
from r03d_live_gap import measure
from r03d_history_keep import KeptRecall,Body,pins,trial,TASK

def attach(messages,snapshot,state,lookup):
    if not snapshot or snapshot['state_id']!=state:return messages
    result=list(messages)
    for i,m in enumerate(messages):
        if not KeptRecall.camera_pair(m):continue
        first,*tail=m['content']
        meta=json.loads(first['text'])
        if meta['snapshot']!=snapshot:continue
        meta['measured_aperture']=lookup()
        result[i]=dict(m,content=[dict(first,text=json.dumps(meta)),*tail])
    return result

class Sense(KeptRecall):
    def prepare_context(self,payload,spent):
        w=super().prepare_context(payload,spent)
        if self.unknown or self.readonly:return w
        def lookup():
            ref=self.snapshot['snapshot_id']
            if getattr(self,'gap_id',None)!=ref:
                start=time.monotonic()
                r=measure(self.arm.run/'actual.xml',self.arm.data)
                self.event('depth_gap',snapshot_id=ref,measurement=r,seconds=time.monotonic()-start)
                self.gap_id,self.gap=ref,r
            return dict(depth_samples_between_current_fingertips={k:v and v['visible_samples'] for k,v in self.gap.items()},
                        limits='Visible depth only. Zero can mean empty or occluded. Positive counts do not prove identity, contact or retention.')
        return dict(w,messages=attach(w['messages'],self.snapshot,self.current()['id'],lookup))

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_paced'))
    try:
        s=Sense(b,'conditional')
        try:trial(s,TASK+' Consult past_contact_records and assess whether those records apply here. Choose your own actions.',s.deadline)
        finally:s.close()
    finally:b.close()

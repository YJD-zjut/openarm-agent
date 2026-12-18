"""Compact sampled visibility changes along the user's proposed trajectory."""
import numpy as np

def intervals(states,path,counts,fk):
    if not len(states)==len(path)==len(counts):raise ValueError('sample count')
    spans=[]
    for i,(state,count) in enumerate(zip(states,counts)):
        label=('unknown' if count is None else 'observed' if count else 'none',
               bool(state['palm']),bool(state['finger']),bool(state['self_contact']))
        if not spans or spans[-1]['flags']!=label:
            spans.append(dict(flags=label,start=i,first_m=fk(np.asarray(path[i]))[0].tolist()))
        spans[-1]['end']=i
    for span in spans:
        span['last_m']=fk(np.asarray(path[span['end']]))[0].tolist()
    return dict(flags='visible samples between tips, palm overlap, finger overlap, self contact',
                spans=spans,limits='Predicted sampled TCP world positions only. No object labels, contact or grasp guarantees. Occlusion possible. Not executable references.')

if __name__=='__main__':
    from r03d_sense import Sense,Body,pins,trial,TASK
    from r03_plan import predict
    class Profile(Sense):
        @staticmethod
        def predict_path(xml,p,q,goal):
            return predict(xml,p,q,goal,locate=True,inspect_gap=True,profile=True)
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_paced'))
    try:
        s=Profile(b,'conditional')
        try:trial(s,TASK,s.deadline)
        finally:s.close()
    finally:b.close()

"""C17 reuse frozen servo13 modes; unchanged pose, checks and writer."""
from r03c import Workspace,pins,Body,sys
def run(mode):
    if mode not in ('old','pd'):raise ValueError(mode)
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,servo=mode))
    try:
        s=Workspace(b,'conditional')
        try:
            s.source='deterministic'
            a=dict(frame='world',xyz_m=[.076,-.09,.20],yaw_world_rad=0)
            p=s.actor('preview','preview_move',a)
            if p['status']!='read' or any(p['prediction']['peak'].values()):raise RuntimeError('preview')
            r=s.actor('path','follow_plan',dict(ref=p['ref'],segments=4))
            print('path',r['status'],s.current()['steps'])
            if r['status']!='motion_completed' or s.unknown or s.current()['locked']:return
            r=s.actor('hold','maintain_pose',dict(reference='last_target',steps=12))
            print('hold',r['status'],s.current()['steps'])
        finally:s.close()
    finally:b.close()
if __name__=='__main__':run(sys.argv[1])

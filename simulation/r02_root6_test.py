"""One initialization and protected empty-hand movement, never a holdout score."""
from pathlib import Path
from r02_family import verify
from r02_fixed import Body,Local,pins

config=dict(fixture14=3502,initial=0,r02_family='root6')
if __name__=='__main__':
    path=Path('runs/cross14/3502/states.npy')
    verify(path,config,0,True,375)
    for args in [({},0,True,375),(config,1,True,375),(config,0,False,375),(config,0,True,172)]:
        try:
            verify(path,*args)
        except ValueError:
            continue
        raise AssertionError(args)
    pins()
    arm=Body(config)
    try:
        s=Local(arm,'S5')
        try:
            s.source='deterministic'
            print(s.actor('empty','move',dict(frame='world',xyz_m=[-.12,-.02,.26],yaw_world_rad=0)))
        finally:
            s.close()
    finally:
        arm.close()

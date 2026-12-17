"""Native 768 capture on explicit demand. No action or object metadata."""
import time
import numpy as np

CAMS=('agentview','robot0_eye_in_hand')

def crop(camera,x,y):
    if camera not in CAMS or not all(type(p)==int and 0<=p<384 for p in (x,y)):
        raise ValueError('invalid pixel or camera')
    return [max(0,min(384,2*p-192)) for p in (x,y)]

def render(sim,cu,out,i,count,state,camera):
    if camera not in CAMS:
        raise ValueError('unsupported camera')
    stamp=time.monotonic_ns()
    rgb,depth=sim.render(camera_name=camera,width=768,height=768,depth=True)
    z=cu.get_real_depth_map(sim,depth[::-1].squeeze())
    np.savez(out/f'{i}.npz',**state,camera=camera,steps=count,capture_ns=stamp,
             rgb=rgb[::-1],z=z,K=cu.get_camera_intrinsic_matrix(sim,camera,768,768),
             T=cu.get_camera_extrinsic_matrix(sim,camera))

def metric(d,origin,x,y):
    if not all(type(p)==int and 0<=p<384 for p in (x,y)):
        raise ValueError('invalid tile pixel')
    u,v=x+origin[0],y+origin[1]
    z=float(d['z'][v,u])
    if not np.isfinite(z) or z<=0:
        raise ValueError('invalid depth')
    xyz=np.linalg.solve(d['K'],[u+.5,v+.5,1])*z
    world=d['T']@np.r_[xyz,1]
    if not np.isfinite(world).all():
        raise ValueError('invalid transform')
    return dict(native_pixel=[u,v],depth_m=z,world_m=world[:3].tolist())

def capture(s,a):
    if set(a)!={'camera','x','y','snapshot_id'} or not s.snapshot or (
        a['snapshot_id']!=s.snapshot['snapshot_id'] or s.snapshot['state_id']!=s.current()['id']):
        raise ValueError('stale or invalid reference')
    if s.unknown or s.log.inflight:
        raise RuntimeError('no confirmed boundary')
    origin=crop(a['camera'],a['x'],a['y'])
    arm=s.arm
    old=arm.data
    try:
        arm.frame(dict(r02_detail=a['camera']))
        d=arm.data
        if (str(d['camera'])!=a['camera'] or int(d['steps'])!=int(old['steps'])
                or float(d['time'])!=float(old['time']) or not np.array_equal(d['eef'],old['eef'])
                or d['rgb'].shape!=(768,768,3) or d['z'].shape!=(768,768)
                or not np.allclose(d['T'],old[a['camera']+'_T'],atol=1e-8,rtol=0)):
            raise RuntimeError('inconsistent detail packet')
        u,v=origin
        tile=d['rgb'][v:v+384,u:u+384]
        if not np.ptp(tile):
            raise RuntimeError('blank tile')
        result=dict(status='read',source_snapshot=a['snapshot_id'],camera=a['camera'],
                    source_size=768,origin_native=origin,packet=arm.i-1,
                    capture_ns=int(d['capture_ns']),sim_s=float(d['time']),
                    center_surface=metric(d,origin,192,192))
        return result,tile
    finally:
        arm.data=old

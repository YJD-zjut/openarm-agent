"""A registered time law only. Neither the path nor the tracking guard is replaced."""
import ctypes as C
from functools import lru_cache
import os
from pathlib import Path
import subprocess
import numpy as np

from backend import put
from .plane import Plane
from .upstream import sha


@lru_cache(maxsize=1)
def load():
    folder=Path(os.environ['R04_OUTPUT'])
    src=Path(__file__).with_suffix('.cpp')
    so=folder/'profile.so'
    if so.exists():
        raise FileExistsError(so)
    from .deps import prefix, version
    root=prefix()
    package=version('ros-humble-ruckig')
    lib=root/'lib/x86_64-linux-gnu'
    subprocess.run(['/usr/bin/g++','-std=c++17','-O2','-shared','-fPIC',str(src),
        '-I'+str(root/'include'),'-L'+str(lib),'-Wl,-rpath,'+str(lib),'-lruckig','-o',str(so)],check=True)
    put(folder/'profile.json',dict(component=package,license='MIT',
            binding=sha(src),binary=sha(so),library=sha(lib/'libruckig.so')))
    obj=C.CDLL(str(so))
    obj.profile_ms.argtypes=[C.c_int,C.c_void_p,C.c_int]
    obj.profile_ms.restype=C.c_int
    obj.brake_ms.argtypes=[C.c_int,C.c_void_p,C.c_void_p,C.c_int]
    obj.brake_ms.restype=C.c_int
    return obj


def profile(ms):
    func=load().profile_ms
    n=func(ms,None,0)
    if n<ms:
        raise ValueError('retime_failure')
    buf=np.empty((n+1,3),np.float64)
    if func(ms,buf.ctypes.data,n)!=n or not np.isfinite(buf).all():
        raise ValueError('invalid_ruckig_output')
    p,v,a=buf.T
    sec=ms*.001
    peak=np.array([abs(v).max(),abs(a).max(),abs(np.diff(a)).max()/.001])
    bounds=np.array([1.5/sec,6/sec**2,12/sec**3])
    if not (np.allclose(buf[[0,-1]],[[0.,0.,0.],[1.,0.,0.]],atol=1e-10,rtol=0)
            and np.all(np.diff(p)>0) and np.all(peak <= bounds*(1+1e-9))):
        raise ValueError('retime_limits')
    p[-1]=1.
    return buf,dict(source='ruckig',baseline_ms=ms,reference_ms=n,
            path_peak_vaj=peak.tolist(),path_bounds_vaj=bounds.tolist())


def produce(ms):
    buf,meta=profile(ms)
    return buf[1:,0],meta


class Smooth(Plane):
    def segment_progress(self,label,n):
        if label!='lower':
            return None
        if self.m.opt.timestep!=.001:
            raise ValueError('simulation_tick')
        return produce(n)


if __name__=='__main__':
    import sys
    from .plane_control import compare
    load()
    print(compare(Smooth,sys.argv[1]),flush=True)

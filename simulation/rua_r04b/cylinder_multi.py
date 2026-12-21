"""Developer-only E01 matched sensitivity. Different simulated physics, same guards."""
import runpy
import backend
from backend import mj

original=backend.make
def candidate(cfg):
    m=original(cfg)
    assert mj.__version__=='3.6.0' and cfg['case']=='E01-hold'
    bit=int(mj.mjtEnableBit.mjENBL_MULTICCD)
    assert not m.opt.enableflags & bit
    m.opt.enableflags|=bit
    return m

if __name__=='__main__':
    # Process-local factory at the existing constructor, before any dynamics.
    backend.make=candidate
    try:
        runpy.run_module('rua_r04b.cylinder',run_name='__main__')
    finally:
        backend.make=original

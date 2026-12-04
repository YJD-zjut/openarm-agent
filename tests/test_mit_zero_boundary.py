import numpy as np
import pytest
from mit_zero_boundary import J4ZeroBoundary


def test_boundary_is_scoped_and_latches_closed():
    lower=np.full(7,-1.); lower[3]=0.; upper=np.full(7,2.)
    q=np.zeros(7); q[3]=32767*25/65535-12.5
    gate=J4ZeroBoundary()
    assert gate.check(q,lower,upper,'preflight',0)
    assert gate.check(q,lower,upper,'reentry',.9)
    with pytest.raises(RuntimeError): gate.check(q,lower,upper,'reentry',1.01)
    interior=q.copy(); interior[3]=.0002
    assert not gate.check(interior,lower,upper,'reentry',.8)
    with pytest.raises(RuntimeError): gate.check(q,lower,upper,'reentry',.9)


def test_no_other_limit_or_extra_code_is_exempted():
    lower=np.full(7,-1.); lower[3]=0.; upper=np.full(7,2.)
    for joint,value in [(3,32766*25/65535-12.5),(0,-1.01),(4,2.01),(2,float('nan'))]:
        q=np.zeros(7); q[joint]=value
        with pytest.raises(RuntimeError): J4ZeroBoundary().check(q,lower,upper,'preflight',0)

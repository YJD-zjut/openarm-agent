import numpy as np
import pytest
from mit_initial_zero_code import InitialZeroCode


def test_initial_code_has_no_response_deadline_but_no_extra_negative_code():
    lower=np.full(7,-1.); lower[3]=0.; upper=np.full(7,2.)
    q=np.zeros(7); q[3]=32767*25/65535-12.5
    gate=InitialZeroCode()
    assert gate.check(q,lower,upper,'reentry',5)
    bad=q.copy(); bad[3]=32766*25/65535-12.5
    with pytest.raises(RuntimeError): gate.check(bad,lower,upper,'reentry',5)
    inside=q.copy();inside[3]=.0002
    assert not gate.check(inside,lower,upper,'reentry',6)
    with pytest.raises(RuntimeError): gate.check(q,lower,upper,'reentry',7)
    with pytest.raises(RuntimeError): InitialZeroCode().check(q,lower,upper,'reentry_hold',30)

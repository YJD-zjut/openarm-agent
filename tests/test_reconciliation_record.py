import numpy as np
import pytest
from scripts.reconcile_basic_handoff_failure import hold_record


def test_capture_array_and_wire_list():
    assert hold_record(np.arange(7), [0.1]*7) == dict(actual_rad=list(range(7)), wire_rad=[0.1]*7)


@pytest.mark.parametrize('invalid', [[], [0]*8, [np.nan]*7, [[0]]*7])
def test_invalid_wire(invalid):
    with pytest.raises(ValueError):
        hold_record(np.zeros(7), invalid)

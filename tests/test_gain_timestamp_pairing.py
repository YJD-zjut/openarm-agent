import pytest
from gain_timestamp_pairing import review_gain_pairing


def test_compare_source_time_not_latest_gain_or_callback_receive_time():
    source=1_000_000_000
    # Native value66.02 is consistent with the older packet; latest code542
    # must not be used as if it had the same source time.
    history=[(source-10_000_000,540),(source+90_000_000,542)]
    r=review_gain_pairing(source,source+90_000_000,66.02,history)
    assert r['paired_gain_code']==540
    with pytest.raises(RuntimeError):review_gain_pairing(source,source+120_000_000,66.02,history)


def test_inconsistent_or_unassociated_gain_is_still_rejected():
    source=1_000_000_000
    with pytest.raises(RuntimeError):review_gain_pairing(source,source,66.02,[(source,655)])
    with pytest.raises(RuntimeError):review_gain_pairing(source,source,66.02,[(source-100_000_000,540)])
    with pytest.raises(RuntimeError):review_gain_pairing(source,source,float('nan'),[(source,540)])

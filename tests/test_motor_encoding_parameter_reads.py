import struct
import pytest
from scripts.read_motor_encoding_parameters import parameter_query,decode_parameter


def test_only_read_query_can_be_constructed():
    assert parameter_query(1,21)==bytes([1,0,0x33,21,0,0,0,0])
    for motor,rid in ((0,21),(9,21),(1,0),(1,55)):
        with pytest.raises(ValueError):parameter_query(motor,rid)


def test_fractional_limits_are_not_truncated():
    reply=bytes([1,0,0x33,21])+struct.pack("<f",12.5)
    assert decode_parameter(reply,1,21)==12.5


def test_control_mode_is_uint32():
    reply=bytes([4,0,0x33,10])+struct.pack("<I",1)
    assert decode_parameter(reply,4,10)==1


@pytest.mark.parametrize("reply",[b"",bytes([2,0,0x33,21,0,0,0,0]),
                                  bytes([1,0,0x55,21,0,0,0,0]),
                                  bytes([1,0,0x33,22,0,0,0,0])])
def test_unrelated_frames_are_not_parameter_results(reply):
    assert decode_parameter(reply,1,21) is None


def test_nonfinite_value_is_rejected():
    reply=bytes([1,0,0x33,21])+struct.pack("<f",float("nan"))
    with pytest.raises(ValueError):decode_parameter(reply,1,21)


@pytest.mark.parametrize('rid', [1, 3, 9, 13, 14, 24, 25, 26, 27, 28, 33, 36])
def test_extra_diagnostics_are_opt_in_and_j6_only(rid):
    with pytest.raises(ValueError):
        parameter_query(6, rid)
    with pytest.raises(ValueError):
        parameter_query(1, rid, j6_diagnostics=True)
    assert parameter_query(6, rid, j6_diagnostics=True) == bytes([6, 0, 0x33, rid, 0, 0, 0, 0])


@pytest.mark.parametrize('rid', [9, 13, 14, 36])
def test_diagnostic_integer_types_match_sdk(rid):
    reply = bytes([6, 0, 0x33, rid]) + struct.pack('<I', 1234)
    assert decode_parameter(reply, 6, rid) == 1234


def test_unsafe_or_unreviewed_registers_remain_rejected():
    for rid in (0, 50, 54, 55, 80, 81):
        with pytest.raises(ValueError):
            parameter_query(6, rid, j6_diagnostics=True)


def test_driver_guard_precedes_socket_even_for_diagnostics(monkeypatch, tmp_path):
    import scripts.read_motor_encoding_parameters as tool
    monkeypatch.setattr('sys.argv', ['reader', '--j6-diagnostics', '--output', str(tmp_path / 'read.json')])
    def refuse():
        raise RuntimeError('driver active')
    monkeypatch.setattr(tool, 'require_driver_stopped', refuse)
    monkeypatch.setattr(tool.socket, 'socket', lambda *args: pytest.fail('Socket opened before guard'))
    with pytest.raises(RuntimeError, match='driver active'):
        tool.main()


def test_diagnostics_only_emit_j6_reads_and_do_not_validate_unknown_limits(monkeypatch, tmp_path):
    import json
    import scripts.read_motor_encoding_parameters as tool
    output = tmp_path / 'read.json'
    sent = []
    class FakeSocket:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def setsockopt(self, *args): pass
        def bind(self, *args): pass
        def settimeout(self, *args): pass
        def send(self, frame):
            payload = frame[8:16]
            assert payload[:3] == bytes([6, 0, 0x33])
            assert payload[4:] == bytes(4)
            sent.append(payload)
            rid = payload[3]
            value = {10: 1, 21: 12.5, 22: 30., 23: 10.}.get(rid, 123 if rid in (9, 13, 14, 36) else .5)
            integer = 7 <= rid <= 10 or 13 <= rid <= 16 or 35 <= rid <= 36
            reply = payload[:4] + struct.pack('<I' if integer else '<f', value)
            self.reply = struct.pack('=IBB2x64s', 0x16, 8, 1, reply)
        def recv(self, size): return self.reply
    monkeypatch.setattr('sys.argv', ['reader', '--j6-diagnostics', '--output', str(output)])
    monkeypatch.setattr(tool, 'require_driver_stopped', lambda: None)
    monkeypatch.setattr(tool.socket, 'socket', lambda *args: FakeSocket())
    assert tool.main() == 0
    report = json.loads(output.read_text())
    assert set(report['motors']) == {'6'}
    assert report['motors']['6']['OC_Value']['match'] is None
    assert report['all_replied'] and report['all_match']
    assert len(sent) == len(tool.PARAMETERS) + len(tool.J6_DIAGNOSTICS)

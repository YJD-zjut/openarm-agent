import pytest

from src.teleop.can_link_guard import CanLinkGuard


def make_links(root):
    for name in ('can0', 'can1'):
        path = root / name
        path.mkdir()
        (path / 'type').write_text('280\n')
        (path / 'carrier').write_text('1\n')
        (path / 'operstate').write_text('up\n')
    return CanLinkGuard({'leader': 'can1', 'follower': 'can0'}, root)


def test_bus_off_blocks_even_with_ros_state_available(tmp_path):
    guard = make_links(tmp_path)
    guard.check()
    (tmp_path / 'can1' / 'carrier').write_text('0\n')
    (tmp_path / 'can1' / 'operstate').write_text('down\n')
    with pytest.raises(RuntimeError, match='leader CAN can1 link fault'):
        guard.check()


def test_missing_device_fails_closed(tmp_path):
    guard = make_links(tmp_path)
    (tmp_path / 'can0' / 'carrier').unlink()
    with pytest.raises(RuntimeError, match='follower CAN can0 unavailable'):
        guard.check()


def test_wrong_link_type_and_alias_are_rejected(tmp_path):
    guard = make_links(tmp_path)
    (tmp_path / 'can0' / 'type').write_text('1\n')
    with pytest.raises(RuntimeError, match='link fault'):
        guard.check()
    with pytest.raises(ValueError, match='distinct'):
        CanLinkGuard({'leader': 'can0', 'follower': 'can0'})

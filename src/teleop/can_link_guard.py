from pathlib import Path


class CanLinkGuard:
    """Reject bus-off/disconnected SocketCAN links even if ROS republishes state.

    Carrier alone cannot detect missing individual motor feedback. The driver
    still needs per-motor receive freshness checks for that separate failure.
    """

    def __init__(self, interfaces, sysfs_root=Path('/sys/class/net')):
        if not interfaces or len(set(interfaces.values())) != len(interfaces):
            raise ValueError('distinct leader/follower CAN interfaces are required')
        self.interfaces = dict(interfaces)
        self.root = Path(sysfs_root)
        for name in self.interfaces.values():
            if not isinstance(name, str) or not name or Path(name).name != name or name in {'.', '..'}:
                raise ValueError('invalid CAN interface name')

    def check(self):
        for role, name in self.interfaces.items():
            path = self.root / name
            try:
                device_type = (path / 'type').read_text().strip()
                carrier = (path / 'carrier').read_text().strip()
                state = (path / 'operstate').read_text().strip()
            except OSError as exc:
                raise RuntimeError(f'{role} CAN {name} unavailable; follower blocked') from exc
            if device_type != '280' or carrier != '1' or state != 'up':
                raise RuntimeError(
                    f'{role} CAN {name} link fault (carrier={carrier}, state={state}); '
                    'cached joint_states cannot authorize following'
                )

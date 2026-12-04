"""Adapter self-status only: deliberately no RobotBridge or ROS imports."""
from .. import __version__


def get_adapter_status():
    return {
        "adapter": "openarm-readonly", "version": __version__, "stage": "3.1",
        "status": "ready", "transport": "stdio", "read_only": True,
        "robot_connected": False, "robot_data_available": False,
        "robot_state": "not_connected", "data_source": "adapter_self",
    }

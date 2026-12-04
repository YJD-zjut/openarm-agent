"""Report adapter capabilities; no skill dispatcher is imported or constructed."""
from ..contracts import DENIED_CAPABILITIES, TOOL_NAMES


def get_adapter_capabilities():
    return {
        "stage": "3.1", "read_only": True, "tools": list(TOOL_NAMES),
        "supported": ["adapter_self_inspection"],
        "denied": list(DENIED_CAPABILITIES),
        "robot_bridge_connected": False, "skill_graph_connected": False,
        "resources": [],
    }

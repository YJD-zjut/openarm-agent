"""Report adapter capabilities; no skill dispatcher is imported or constructed."""
from ..contracts import DENIED_CAPABILITIES, TOOL_NAMES


def get_adapter_capabilities():
    return {
        "robot": {
            "project": "OpenArm RUA V3.0", "hardware": "dual arm, guarded tools right only",
            "model": "generated/v10_bimanual_stock_gravity.urdf",
            "right_joint_1_to_7_rad_model_only": [
                [-1.396263,3.490659],[-0.17453267320510335,3.3161253267948965],
                [-1.570796,1.570796],[0,2.443461],[-1.570796,1.570796],
                [-0.785398,0.785398],[-1.570796,1.570796]],
            "tcp": "openarm_right_hand_tcp, +0.067 m along hand Z. +Z approach, Y jaw span, X = Y cross Z. Right/left pads open along -Y/+Y. Slide 0..0.044 m per finger, not jaw gap.",
            "relative": "Measured planner start p,R. D=Exp(rotation vector rad). base: p+d,D R. tcp: p+R d,R D. d metres. Rotation about TCP.",
            "views": {"d415":"fixed chest RGB-D", "d435":"wrist RGB-D moves with hand. Camera axes differ from TCP. Hidden pad may be predicted only."},
            "calibration": "working_calibration.json (20261210), unchanged mounts only. Check current provenance. Extrinsics not independently verified.",
            "limits": "Model limits do not authorize motion. No generic absolute pose or verified pick-place tool. FK via state, IK and collision planning via guarded actions.",
            "feedback": "Submission, planning, arrival and object effect are distinct. Query get_operation_status when registered. Never replay unknown motion."
        },
        "stage": "3.1", "read_only": True, "tools": list(TOOL_NAMES),
        "supported": ["adapter_self_inspection"],
        "denied": list(DENIED_CAPABILITIES),
        "robot_bridge_connected": False, "skill_graph_connected": False,
        "resources": [],
    }

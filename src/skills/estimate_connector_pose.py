from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from assembly.assembly_state import AssemblyState
from perception.connector_pose import ConnectorTemplateLibrary


def estimate_connector_pose(
    state: AssemblyState,
    *,
    source_block: str,
    source_connector: str,
    target_block: str,
    target_connector: str,
    block_type: str = "block_20mm",
    template_path: Path = Path("config/connector_templates.yaml"),
    pre_contact_offset_m: float = 0.008,
) -> dict[str, Any]:
    """Compute connector poses and a conservative pre-contact target.

    The source peg is oriented opposite the target hole axis. The returned
    target is geometric planning data only; it does not command a robot.
    """
    source = state.graph.get_block(source_block)
    target = state.graph.get_block(target_block)
    if source.pose is None or target.pose is None:
        raise ValueError("Both blocks need a base-frame 4x4 pose before connector estimation")
    templates = ConnectorTemplateLibrary.from_yaml(template_path)
    poses = {
        "source": templates.connector_pose(block_type, source_connector, np.asarray(source.pose)),
        "target": templates.connector_pose(block_type, target_connector, np.asarray(target.pose)),
    }
    target_pose = poses["target"]
    hole_axis = np.asarray(target_pose.axis_world, dtype=np.float64)
    pre_contact = np.asarray(target_pose.T_world_connector, dtype=np.float64).copy()
    pre_contact[:3, 3] -= hole_axis * float(pre_contact_offset_m)
    return {
        "source_connector": poses["source"].to_dict(),
        "target_connector": poses["target"].to_dict(),
        "pre_contact_pose": pre_contact.tolist(),
        "pre_contact_offset_m": float(pre_contact_offset_m),
        "source_axis_should_align_to": (-hole_axis).tolist(),
    }

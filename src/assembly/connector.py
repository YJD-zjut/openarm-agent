from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class ConnectorState:
    name: str
    connector_type: str
    occupied: bool = False
    connected_block: str | None = None
    connected_connector: str | None = None
    pose: list[list[float]] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ConnectorState":
        return cls(
            name=str(payload["name"]),
            connector_type=str(payload["connector_type"]),
            occupied=bool(payload.get("occupied", False)),
            connected_block=payload.get("connected_block"),
            connected_connector=payload.get("connected_connector"),
            pose=payload.get("pose"),
        )


@dataclass
class BlockNode:
    block_id: str
    color: str | None = None
    pose: list[list[float]] | None = None
    connectors: dict[str, ConnectorState] = field(default_factory=dict)
    in_assembly: bool = False
    assembly_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "block_id": self.block_id,
            "color": self.color,
            "pose": self.pose,
            "connectors": {name: connector.to_dict() for name, connector in self.connectors.items()},
            "in_assembly": self.in_assembly,
            "assembly_id": self.assembly_id,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "BlockNode":
        return cls(
            block_id=str(payload["block_id"]),
            color=payload.get("color"),
            pose=payload.get("pose"),
            connectors={
                name: ConnectorState.from_dict(connector)
                for name, connector in payload.get("connectors", {}).items()
            },
            in_assembly=bool(payload.get("in_assembly", False)),
            assembly_id=payload.get("assembly_id"),
        )


@dataclass
class Connection:
    source_block: str
    source_connector: str
    target_block: str
    target_connector: str
    relative_pose: list[list[float]] | None = None
    confidence: float | None = None
    verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "Connection":
        return cls(
            source_block=str(payload["source_block"]),
            source_connector=str(payload["source_connector"]),
            target_block=str(payload["target_block"]),
            target_connector=str(payload["target_connector"]),
            relative_pose=payload.get("relative_pose"),
            confidence=payload.get("confidence"),
            verified=bool(payload.get("verified", False)),
        )

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from assembly.connector import BlockNode, Connection, ConnectorState


DEFAULT_BLOCK_CONNECTORS = {
    "peg": "peg",
    "bottom_hole": "hole",
    "left_hole": "hole",
    "right_hole": "hole",
    "front_hole": "hole",
    "back_hole": "hole",
}


@dataclass
class AssemblyGraph:
    nodes: dict[str, BlockNode] = field(default_factory=dict)
    edges: list[Connection] = field(default_factory=list)

    def add_block(
        self,
        block_id: str,
        *,
        color: str | None = None,
        pose: list[list[float]] | None = None,
        connectors: dict[str, str] | None = None,
    ) -> BlockNode:
        if block_id in self.nodes:
            node = self.nodes[block_id]
            if color is not None:
                node.color = color
            if pose is not None:
                node.pose = pose
            return node
        connector_types = connectors or DEFAULT_BLOCK_CONNECTORS
        node = BlockNode(
            block_id=block_id,
            color=color,
            pose=pose,
            connectors={
                name: ConnectorState(name=name, connector_type=connector_type)
                for name, connector_type in connector_types.items()
            },
        )
        self.nodes[block_id] = node
        return node

    def get_block(self, block_id: str) -> BlockNode:
        try:
            return self.nodes[block_id]
        except KeyError as exc:
            raise ValueError(f"Unknown block: {block_id}") from exc

    def connector(self, block_id: str, connector_name: str) -> ConnectorState:
        block = self.get_block(block_id)
        try:
            return block.connectors[connector_name]
        except KeyError as exc:
            raise ValueError(f"Unknown connector {block_id}.{connector_name}") from exc

    def can_connect(
        self,
        source_block: str,
        source_connector: str,
        target_block: str,
        target_connector: str,
    ) -> bool:
        if source_block == target_block:
            return False
        source = self.connector(source_block, source_connector)
        target = self.connector(target_block, target_connector)
        connector_types = {source.connector_type, target.connector_type}
        return connector_types == {"peg", "hole"} and not source.occupied and not target.occupied

    def add_connection(
        self,
        source_block: str,
        source_connector: str,
        target_block: str,
        target_connector: str,
        *,
        relative_pose: list[list[float]] | None = None,
        confidence: float | None = None,
        verified: bool = True,
    ) -> Connection:
        if not self.can_connect(source_block, source_connector, target_block, target_connector):
            raise ValueError(
                f"Cannot connect {source_block}.{source_connector} -> {target_block}.{target_connector}"
            )
        source = self.connector(source_block, source_connector)
        target = self.connector(target_block, target_connector)
        source.occupied = True
        source.connected_block = target_block
        source.connected_connector = target_connector
        target.occupied = True
        target.connected_block = source_block
        target.connected_connector = source_connector

        connection = Connection(
            source_block=source_block,
            source_connector=source_connector,
            target_block=target_block,
            target_connector=target_connector,
            relative_pose=relative_pose,
            confidence=confidence,
            verified=verified,
        )
        self.edges.append(connection)
        self._mark_assembly_members(source_block, target_block)
        return connection

    def is_connected(self, source_block: str, source_connector: str, target_block: str, target_connector: str) -> bool:
        return any(
            edge.source_block == source_block
            and edge.source_connector == source_connector
            and edge.target_block == target_block
            and edge.target_connector == target_connector
            for edge in self.edges
        )

    def assembly_blocks(self) -> set[str]:
        return {block_id for block_id, node in self.nodes.items() if node.in_assembly}

    def free_holes(self, block_id: str) -> list[str]:
        block = self.get_block(block_id)
        return [
            name
            for name, connector in block.connectors.items()
            if connector.connector_type == "hole" and not connector.occupied
        ]

    def _mark_assembly_members(self, *block_ids: str) -> None:
        existing = [self.nodes[block_id].assembly_id for block_id in block_ids if self.nodes[block_id].assembly_id]
        assembly_id = existing[0] if existing else f"assembly_{len(self.assembly_blocks()) + 1}"
        changed = True
        for block_id in block_ids:
            node = self.nodes[block_id]
            node.in_assembly = True
            node.assembly_id = assembly_id
        while changed:
            changed = False
            for edge in self.edges:
                a = self.nodes[edge.source_block]
                b = self.nodes[edge.target_block]
                if a.assembly_id == assembly_id and b.assembly_id != assembly_id:
                    b.in_assembly = True
                    b.assembly_id = assembly_id
                    changed = True
                if b.assembly_id == assembly_id and a.assembly_id != assembly_id:
                    a.in_assembly = True
                    a.assembly_id = assembly_id
                    changed = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "nodes": {block_id: node.to_dict() for block_id, node in self.nodes.items()},
            "edges": [edge.to_dict() for edge in self.edges],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "AssemblyGraph":
        return cls(
            nodes={
                block_id: BlockNode.from_dict(node)
                for block_id, node in payload.get("nodes", {}).items()
            },
            edges=[Connection.from_dict(edge) for edge in payload.get("edges", [])],
        )

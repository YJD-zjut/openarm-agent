from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from assembly.assembly_graph import AssemblyGraph


@dataclass
class AssemblyState:
    graph: AssemblyGraph = field(default_factory=AssemblyGraph)
    root_block: str | None = None
    completed_connections: list[str] = field(default_factory=list)
    failed_attempts: list[dict[str, Any]] = field(default_factory=list)

    def mark_connection_success(
        self,
        *,
        source_block: str,
        source_connector: str,
        target_block: str,
        target_connector: str,
        confidence: float | None = None,
        relative_pose: list[list[float]] | None = None,
    ) -> None:
        self.graph.add_connection(
            source_block,
            source_connector,
            target_block,
            target_connector,
            confidence=confidence,
            relative_pose=relative_pose,
            verified=True,
        )
        key = f"{source_block}.{source_connector}->{target_block}.{target_connector}"
        if key not in self.completed_connections:
            self.completed_connections.append(key)

    def record_failure(self, step: dict[str, Any], reason: str) -> None:
        self.failed_attempts.append({"step": dict(step), "reason": reason})

    def to_dict(self) -> dict[str, Any]:
        return {
            "graph": self.graph.to_dict(),
            "root_block": self.root_block,
            "completed_connections": list(self.completed_connections),
            "failed_attempts": list(self.failed_attempts),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "AssemblyState":
        return cls(
            graph=AssemblyGraph.from_dict(payload.get("graph", {})),
            root_block=payload.get("root_block"),
            completed_connections=list(payload.get("completed_connections", [])),
            failed_attempts=list(payload.get("failed_attempts", [])),
        )

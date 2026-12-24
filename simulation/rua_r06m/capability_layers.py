"""Explicit five-layer capability accounting for Self/World evidence.

This module is deliberately read-only.  It does not discover capabilities,
grant authority, choose a target, or infer Agent use from an advertised tool.
Each layer must be supplied by an evidence producer.  Missing evidence stays
``unknown`` so a planning refusal cannot be mistaken for a physical limit.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Iterable, Mapping
import json
import sys


UNKNOWN = "unknown"
TRI_STATE = frozenset((True, False, UNKNOWN))
LAYERS = (
    "physical_potential",
    "implemented",
    "authorized",
    "exposed",
    "used",
)


@dataclass(frozen=True)
class LayerEvidence:
    """One explicit observation at one capability layer."""

    value: bool | str
    source: str
    scope: str = "unspecified"
    event_id: str | None = None
    observed_at: str | None = None
    note: str | None = None

    def __post_init__(self) -> None:
        if not (type(self.value) is bool or (isinstance(self.value, str) and self.value == UNKNOWN)):
            raise ValueError("layer value must be true, false or unknown")
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("layer source is required")
        if not isinstance(self.scope, str) or not self.scope.strip():
            raise ValueError("layer scope is required")


@dataclass(frozen=True)
class CapabilityRecord:
    name: str
    layers: Mapping[str, LayerEvidence]
    evidence_quality: str
    findings: tuple[str, ...]

    def as_json(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "layers": {k: asdict(v) for k, v in self.layers.items()},
            "evidence_quality": self.evidence_quality,
            "findings": list(self.findings),
        }


def _tri(value: Any) -> bool | str:
    if value is None:
        return UNKNOWN
    if type(value) is bool or (isinstance(value, str) and value == UNKNOWN):
        return value
    raise ValueError(f"invalid tri-state value: {value!r}")


def _coerce_evidence(layer: str, value: Any) -> LayerEvidence:
    if isinstance(value, LayerEvidence):
        return value
    if isinstance(value, Mapping):
        allowed = {"value", "source", "scope", "event_id", "observed_at", "note"}
        extra = set(value) - allowed
        if extra:
            raise ValueError(f"unexpected fields for {layer}: {sorted(extra)}")
        if "source" not in value:
            raise ValueError(f"missing source for {layer}")
        return LayerEvidence(
            value=_tri(value.get("value")),
            source=value["source"],
            scope=value.get("scope", "unspecified"),
            event_id=value.get("event_id"),
            observed_at=value.get("observed_at"),
            note=value.get("note"),
        )
    return LayerEvidence(value=_tri(value), source="unspecified")


def record(name: str, layers: Mapping[str, Any]) -> CapabilityRecord:
    """Build a validated record without filling missing layers."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("capability name is required")
    unknown_layers = set(layers) - set(LAYERS)
    if unknown_layers:
        raise ValueError(f"unknown capability layers: {sorted(unknown_layers)}")
    normalized = {layer: _coerce_evidence(layer, layers[layer]) for layer in layers}
    normalized = {
        layer: normalized.get(
            layer,
            LayerEvidence(value=UNKNOWN, source="missing", scope="unobserved"),
        )
        for layer in LAYERS
    }

    findings: list[str] = []
    # Only call a pair contradictory when both records describe the same
    # capability context.  A false value from a different task, session or
    # body configuration cannot disprove a positive observation elsewhere.
    dependencies = (
        ("implemented", "physical_potential"),
        ("authorized", "implemented"),
        ("exposed", "authorized"),
        ("exposed", "implemented"),
        ("used", "exposed"),
        ("used", "authorized"),
        ("used", "implemented"),
        ("used", "physical_potential"),
    )
    for downstream, prerequisite in dependencies:
        observed = normalized[downstream]
        prior = normalized[prerequisite]
        if observed.value is not True or prior.value is not False:
            continue
        if observed.scope == prior.scope and observed.scope != "unspecified":
            findings.append(f"positive_{downstream}_conflicts_with_{prerequisite}_false")
        else:
            findings.append(f"{downstream}_{prerequisite}_scope_unlinked")
    if any(x.value == UNKNOWN for x in normalized.values()):
        findings.append("incomplete_layer_evidence")

    if findings:
        quality = "inconsistent_or_incomplete"
    elif all(x.value is True for x in normalized.values()):
        quality = "complete_positive_chain"
    elif normalized["used"].value is False:
        quality = "explicitly_not_used"
    else:
        quality = "complete_nonpositive_chain"
    return CapabilityRecord(name, normalized, quality, tuple(findings))


def report(rows: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Create a deterministic report from JSON-like records."""
    records = [record(row["name"], row.get("layers", {})) for row in rows]
    return {
        "records": [item.as_json() for item in records],
        "summary": {
            "capabilities": len(records),
            "complete_positive_chain": sum(r.evidence_quality == "complete_positive_chain" for r in records),
            "incomplete_or_inconsistent": sum(r.evidence_quality == "inconsistent_or_incomplete" for r in records),
            "explicitly_not_used": sum(r.evidence_quality == "explicitly_not_used" for r in records),
        },
        "scope": (
            "Read-only accounting. A tool advertisement, planner candidate or physical possibility "
            "does not imply exposure or Agent use. Missing and contradictory evidence remain explicit."
        ),
    }


def _controls() -> None:
    positive = record("openarm.read_snapshot", {
        layer: {"value": True, "source": f"fixture.{layer}", "scope": "offline"}
        for layer in LAYERS
    })
    assert positive.evidence_quality == "complete_positive_chain"
    offered = record("openarm.place_preview", {
        "physical_potential": {"value": True, "source": "fixture.body"},
        "implemented": {"value": True, "source": "fixture.code"},
        "authorized": {"value": True, "source": "fixture.policy"},
        "exposed": {"value": True, "source": "fixture.tools"},
        "used": {"value": False, "source": "fixture.calls"},
    })
    assert offered.evidence_quality == "explicitly_not_used"
    missing = record("openarm.grasp", {
        "physical_potential": {"value": True, "source": "fixture.body"},
        "implemented": {"value": UNKNOWN, "source": "fixture.missing"},
    })
    assert "incomplete_layer_evidence" in missing.findings
    contradiction = record("openarm.dispatch", {
        "authorized": {"value": False, "source": "fixture.policy", "scope": "fixture/run"},
        "exposed": {"value": True, "source": "fixture.api", "scope": "fixture/run"},
        "used": {"value": True, "source": "fixture.event", "scope": "fixture/run"},
    })
    assert "positive_exposed_conflicts_with_authorized_false" in contradiction.findings
    assert "positive_used_conflicts_with_authorized_false" in contradiction.findings


if __name__ == "__main__":
    _controls()
    payload = json.load(sys.stdin)
    print(json.dumps(report(payload), ensure_ascii=False, indent=2, sort_keys=True))

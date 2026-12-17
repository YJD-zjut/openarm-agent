"""Audit physical layout ancestry for the R02 acquisition and holdout split."""
import argparse
import hashlib
import json
from pathlib import Path


def lineage(fixtures, fixture):
    """Resolve a fixture's recorded parent chain and state hashes."""
    states = []
    visited = set()
    while True:
        if fixture in visited:
            raise ValueError("fixture parent cycle")
        visited.add(fixture)
        directory = fixtures / str(fixture)
        ancestry = json.loads((directory / "source.json").read_bytes())
        states.append({
            "fixture": fixture,
            "state_sha256": hashlib.sha256((directory / "states.npy").read_bytes()).hexdigest(),
            "source_sha256": hashlib.sha256((directory / "source.json").read_bytes()).hexdigest(),
        })
        if "parent" in ancestry:
            fixture = ancestry["parent"]
            if type(fixture) is not int:
                raise ValueError("invalid fixture parent")
            continue
        source = ancestry.get("source")
        index = ancestry.get("index")
        if not isinstance(source, str) or len(source) != 64 or type(index) is not int:
            raise ValueError("missing original source and initial-state index")
        return {"root": fixture, "family": f"{source}:{index}", "states": states}


def split(fixtures, assignments):
    """Reject shared family or physical state bytes across assigned splits."""
    family_split = {}
    state_split = {}
    report = {}
    for group, members in assignments.items():
        report[group] = []
        for fixture in members:
            record = lineage(fixtures, fixture)
            family = record["family"]
            if family_split.setdefault(family, group) != group:
                raise ValueError(f"fixture {fixture}: source family crosses split")
            for state in record["states"]:
                digest = state["state_sha256"]
                if state_split.setdefault(digest, group) != group:
                    raise ValueError(f"fixture {fixture}: state bytes cross split")
            report[group].append(record)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("assignments", type=Path, help="JSON object mapping split names to fixture IDs")
    args = parser.parse_args()
    assignments = json.loads(args.assignments.read_bytes())
    print(json.dumps(split(args.fixtures, assignments), indent=2))

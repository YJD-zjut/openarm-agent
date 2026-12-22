"""Read-only audit of the actual common Session parser. No body is constructed."""
import copy
import json
import sys

from rua_r05.workspace import Session


def check(path):
    packet = json.loads(path.read_text())["choices"][0]
    session = object.__new__(Session)
    snapshot = {"snapshot_id": "historical-snapshot"}
    parsed = session.parse_calls(packet, snapshot, spatial=True)
    assert [name for _, name, _ in parsed] == ["preview_move", "preview_move"]
    assert [identity for identity, _, _ in parsed] == [
        item["id"] for item in packet["message"]["tool_calls"]
    ]
    for name in ("move", "gripper", "observe", "execute_plan", "workspace"):
        changed = copy.deepcopy(packet)
        changed["message"]["tool_calls"][1]["function"] = dict(
            name=name, arguments="{}"
        )
        assert all(
            name == "invalid_batch"
            for _, name, _ in session.parse_calls(changed, snapshot, spatial=True)
        )
    duplicate = copy.deepcopy(packet)
    duplicate["message"]["tool_calls"][1]["id"] = duplicate["message"]["tool_calls"][0]["id"]
    try:
        session.parse_calls(duplicate, snapshot, spatial=True)
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate ID accepted")
    assert all(
        name == "invalid_batch"
        for _, name, _ in session.parse_calls(packet, None, spatial=True)
    )
    print("two archived preview IDs preserved; five write/refresh mixtures, duplicate ID and missing snapshot rejected; no body constructed")


if __name__ == "__main__":
    from pathlib import Path
    check(Path(sys.argv[1]))

"""Read-only compatibility audit using frozen pre-R02 D041 native requests."""
import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def audit(root):
    runs = root / "lab/simulation/runs"
    for case in map(json.loads, (root / "join.jsonl").read_text().splitlines()):
        directory = runs / case["run"]
        context = list(map(json.loads, (directory / "context.jsonl").read_text().splitlines()))
        assert len(context) == case["requests"], case["key"]
        ledger = list(map(json.loads, (directory / f"{case['run']}.jsonl").read_text().splitlines()))
        proposals = {row["turn"]: row for row in ledger if row["kind"] == "proposal"}
        checked = linked = 0
        for turn, entry in enumerate(context):
            digest = entry["wire"]
            raw = (directory / (digest + ".wire")).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == digest
            wire = json.loads(raw)
            visible = read(directory / f"{turn}.visible.json")
            expected = [
                {key: value for key, value in message.items()
                 if key != "reasoning_content" or message["role"] != "assistant"}
                for message in visible["messages"]
            ]
            assert wire == {**visible, "messages": expected}
            native = read(directory / f"{turn}.native.json")
            decoded = read(directory / f"{turn}.response.json")
            assert native["id"] == decoded["id"]
            assert native["usage"] == decoded["usage"]
            if entry.get("reported") is not None:
                assert entry["reported"] == native["usage"]["prompt_tokens"]
            source = read(directory / f"{turn}.request.json")
            proposal = proposals.get(turn)
            if proposal:
                assert hashlib.sha256((directory / f"{turn}.request.json").read_bytes()).hexdigest() == proposal["request"]
                call, = decoded["choices"][0]["message"]["tool_calls"]
                original_call, = native["choices"][0]["message"]["tool_calls"]
                assert call["id"] == original_call["id"]
                assert call["function"]["name"] == original_call["function"]["name"] == proposal["tool"]
                assert json.loads(call["function"]["arguments"]) == proposal["args"]
                linked += 1
            if source != wire:
                checked += 1
        print(case["key"], "wire", len(context), "source_differs", checked, "linked_proposals", linked)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    audit(parser.parse_args().archive)

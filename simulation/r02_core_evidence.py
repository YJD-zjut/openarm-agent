"""Read-only R01 ledger adapter for the R02 Core contract proposal."""
import argparse
import hashlib
import json
from pathlib import Path


def project(raw):
    events = [json.loads(line) for line in raw.splitlines()]
    indexed = {}
    edges = {}
    for position, event in enumerate(events):
        ref = event["id"]
        if ref in indexed:
            raise ValueError(f"duplicate event: {ref}")
        indexed[ref] = (position, event)
        key = event.get("execution")
        if event["kind"] in {"dispatch", "boundary", "effect"}:
            edge = (key, event["kind"])
        elif event["kind"] == "receipt":
            edge = (event["call_id"], "receipt")
        else:
            continue
        if edge in edges:
            raise ValueError(f"duplicate association: {edge}")
        edges[edge] = (position, event)

    records = []
    for position, execution in enumerate(events):
        if execution["kind"] != "execution":
            continue
        ref = execution["id"]
        decision_pos, decision = indexed[execution["decision"]]
        obs_ref = execution["observation"]
        obs_pos, observation = indexed[obs_ref]
        if (not obs_pos < decision_pos < position
                or observation["kind"] != "observation"
                or decision["kind"] != "decision"
                or decision["observation"] != obs_ref):
            raise ValueError(f"invalid decision or observation link: {ref}")
        call_id = decision["intent"]["call_id"]
        previous = position
        linked = {}
        for edge in ((ref, "dispatch"), (ref, "boundary"), (ref, "effect"),
                     (call_id, "receipt")):
            entry = edges.get(edge)
            if entry is None:
                continue
            edge_pos, event = entry
            if edge_pos <= previous:
                raise ValueError(f"out of order association: {ref}")
            linked[event["kind"]] = event
            previous = edge_pos
        receipt = linked.get("receipt", {}).get("result")
        effect = linked.get("effect", {}).get("result")
        proof = linked.get("boundary", {}).get("proof")
        for result in (receipt, effect, proof):
            if result is not None and result.get("execution") != ref:
                raise ValueError(f"result execution mismatch: {ref}")
        if receipt and effect and any(receipt.get(k) != effect.get(k)
                                      for k in ("revision", "status", "operation_number")):
            raise ValueError(f"receipt and effect mismatch: {ref}")
        if proof and effect and proof["revision"] != effect["revision"]:
            raise ValueError(f"boundary revision mismatch: {ref}")
        conflict = bool(
            proof and effect and effect.get("status") == "motion_completed"
            and (proof.get("status") != "segment_finished" or proof.get("first") is not None)
        )
        complete = set(linked) == {"dispatch", "boundary", "effect", "receipt"}
        refs = {kind: event["id"] for kind, event in linked.items()}
        feedback_requests = []
        if "receipt" in linked:
            receipt_pos = indexed[linked["receipt"]["id"]][0]
            preflight_wires = set()
            for event in events[receipt_pos + 1:]:
                if event["kind"] == "preflight":
                    preflight_wires.add(event["wire"])
                elif (event["kind"] == "delivery" and event.get("accepted_response") is True
                      and event.get("wire") in preflight_wires
                      and call_id in event.get("receipt_ids", [])):
                    feedback_requests.append(event["wire"])
        records.append({
            "execution_ref": ref,
            "decision": {"ref": decision["id"], "source": decision["source"],
                         "intent": decision["intent"]},
            "information": {"ref": obs_ref, "snapshot": observation["snapshot"],
                            "effective_input": "unknown"},
            "command": linked.get("dispatch", {}).get("cmd"),
            "receipt": receipt,
            "accepted_feedback_wires": feedback_requests,
            "evidence_refs": refs,
            "effects": {
                "body_response": (receipt or {}).get("body"),
                "interaction": ((receipt or {}).get("body") or {}).get("contact_checks"),
                "local": effect,
                "sustained": None,
                "task": None,
            },
            "coverage": "conflict" if conflict else "linked" if complete else "incomplete",
            "experience_qualification": "unreviewed",
        })
    return {"version": "r02-core-ledger-preview-1",
            "source_sha256": hashlib.sha256(raw).hexdigest(), "records": records}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    args = parser.parse_args()
    print(json.dumps(project(args.ledger.read_bytes()), ensure_ascii=False,
                     allow_nan=False, indent=2))

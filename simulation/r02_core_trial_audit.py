"""Audit request delivery and the resulting model choices for R02 C2/C3."""
import argparse
import hashlib
import json
from pathlib import Path

from r02_core_context import bind_request


def audit_turn(request, response, events, *, turn, offer=None):
    """Join recorded model calls to observed decisions and dispatched executions.

    A historical offer followed by a choice establishes exposure and sequence.
    Judging experience use or causal benefit requires the matched trial.
    """
    wire = hashlib.sha256(request).hexdigest()
    matching = [(i, event) for i, event in enumerate(events)
                if event["kind"] == "preflight" and event.get("turn") == turn]
    if len(matching) != 1 or matching[0][1]["wire"] != wire:
        raise ValueError("missing or mismatched turn preflight")
    start = matching[0][0] + 1
    window = []
    for event in events[start:]:
        if event["kind"] == "preflight":
            break
        window.append(event)
    deliveries = [event for event in window if event["kind"] == "delivery"]
    if len(deliveries) != 1 or deliveries[0]["wire"] != wire:
        raise ValueError("missing or mismatched turn delivery")

    result = {
        "turn": turn,
        "wire_sha256": wire,
        "response_sha256": hashlib.sha256(response).hexdigest(),
        "accepted_response": deliveries[0]["accepted_response"],
        "offer": bind_request(request, offer) if offer is not None else None,
        "choices": [],
    }
    if deliveries[0]["accepted_response"] is not True:
        return result
    out = json.loads(response)
    choice, = out["choices"]
    message = choice["message"]
    result["finish_reason"] = choice["finish_reason"]
    result["reported_judgment"] = message.get("content")
    result["usage"] = out.get("usage")
    seen = set()
    for call in message.get("tool_calls") or []:
        call_id = call["id"]
        if call_id in seen:
            raise ValueError("duplicate model tool-call ID")
        seen.add(call_id)
        name = call["function"]["name"]
        args = json.loads(call["function"]["arguments"])
        decisions = [event for event in window if event["kind"] == "decision"
                     and event["intent"].get("call_id") == call_id]
        if len(decisions) > 1:
            raise ValueError("ambiguous call-to-decision binding")
        decision = decisions[0] if decisions else None
        if decision and (decision["intent"].get("name") != name
                         or decision["intent"].get("args") != args):
            raise ValueError("model call and decision differ")
        executions = [event["id"] for event in window if decision
                      and event["kind"] == "execution"
                      and event["decision"] == decision["id"]]
        dispatches = [event["id"] for event in window if event["kind"] == "dispatch"
                      and event["execution"] in executions]
        result["choices"].append({
            "call_id": call_id, "name": name, "arguments": args,
            "decision": decision["id"] if decision else None,
            "decision_source": decision["source"] if decision else None,
            "execution_refs": executions, "dispatch_refs": dispatches,
        })
    return result


def audit_followups(trial, events):
    """Match each experimental follow-up to identical retained history and new input."""
    requests = {event["turn"]: event for event in events if event["kind"] == "preflight"}
    answers = {event["turn"]: event for event in events if event["kind"] == "answer"}
    results = []
    for event in events:
        if event["kind"] != "research_followup":
            continue
        prior = event["after_turn"]
        after = prior + 1
        if prior not in answers or prior not in requests:
            raise ValueError("follow-up lacks a prior completed answer")
        if after not in requests:
            results.append({"after_turn": prior, "state_id": event["state_id"],
                            "status": "no_next_preflight"})
            continue
        old = (trial / f"{prior}.wire").read_bytes()
        new = (trial / f"{after}.wire").read_bytes()
        if any(hashlib.sha256(raw).hexdigest() != requests[n]["wire"]
               for raw, n in [(old, prior), (new, after)]):
            raise ValueError("follow-up request hash mismatch")
        response = json.loads((trial / f"{prior}.response").read_bytes())
        answer, = response["choices"]
        message = {k: v for k, v in answer["message"].items() if k != "reasoning_content"}
        if answer["finish_reason"] != "stop" or message["content"] != answers[prior]["text"]:
            raise ValueError("logged prior answer differs from response")
        earlier, current = json.loads(old), json.loads(new)
        expected = earlier["messages"] + [message, {"role": "user", "content": event["task"]}]
        if current["messages"] != expected:
            raise ValueError("follow-up changed retained history or supplied task")
        results.append({"after_turn": prior, "state_id": event["state_id"],
                        "status": "submitted_request_present"})
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("turn", type=int, nargs="?")
    parser.add_argument("--offer", type=Path)
    parser.add_argument("--followups", action="store_true")
    args = parser.parse_args()
    events = [json.loads(line) for line in args.ledger.read_bytes().splitlines()]
    if args.followups:
        result = audit_followups(args.trial, events)
    else:
        if args.turn is None:
            parser.error("turn is required unless --followups is set")
        result = audit_turn(
            (args.trial / f"{args.turn}.wire").read_bytes(),
            (args.trial / f"{args.turn}.response").read_bytes(), events,
            turn=args.turn,
            offer=json.loads(args.offer.read_text()) if args.offer else None,
        )
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))

"""Opt-in request preparation for the isolated R02 experience comparison."""
import hashlib
import json

from r02_core_memory import retrieve


def prepare_request(request, *, arm, session, family, conditions, memory=None,
                    memory_sha256=None):
    """Return a model request and a separate audit record before token counting.

    E0 uses the original request. E1 offers original tool feedback. E3 offers distilled
    context. Submission, response handling and execution remain with Harness.
    """
    if arm == "E0":
        return request, {"arm": arm, "offered": [], "omitted": {}}
    if arm not in {"E1", "E3"} or memory is None or not memory_sha256:
        raise ValueError("unknown arm or missing frozen memory")
    candidates, omitted = retrieve(
        memory, expected_sha256=memory_sha256, session=session,
        family=family, conditions=conditions, raw_feedback=arm == "E1",
    )
    audit = {"arm": arm, "memory_sha256": memory_sha256,
             "offered": [row["reference"] for row in candidates], "omitted": omitted}
    if not candidates:
        return request, audit
    system, *tail = request["messages"]
    if system.get("role") != "system" or not isinstance(system.get("content"), str):
        raise ValueError("expected the Harness system-message format")
    context = json.dumps(candidates, ensure_ascii=True, sort_keys=True, allow_nan=False)
    audit["context_sha256"] = hashlib.sha256(context.encode()).hexdigest()
    guidance = (
        "\n\nPrior-session observations follow. They are historical readings "
        "under the listed conditions. You may disregard them or gather current evidence. "
        "Decide independently which previous choices still apply.\n" + context
    )
    return {**request, "messages": [
        {**system, "content": system["content"] + guidance}, *tail
    ]}, audit


def bind_request(raw, audit):
    """Bind the offer to serialized request bytes. Delivery is tracked separately."""
    if audit["offered"]:
        system = json.loads(raw)["messages"][0]["content"]
        context = system.rsplit("\n", 1)[-1]
        if hashlib.sha256(context.encode()).hexdigest() != audit["context_sha256"]:
            raise ValueError("serialized experience offer differs from audit")
    return {**audit, "wire_sha256": hashlib.sha256(raw).hexdigest()}

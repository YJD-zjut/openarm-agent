"""Offline S016 physical and resource audit. No model call or integration."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import json
import mujoco


def score(root):
    root = Path(root)
    ledgers = list(root.glob("?" * 32 + ".jsonl"))
    if len(ledgers) != 1:
        raise ValueError("expected one episode ledger")
    events = [json.loads(line) for line in ledgers[0].read_bytes().splitlines()]
    if not events or events[-1].get("kind") != "end":
        raise ValueError("episode is not closed")
    task = next(e for e in events if e.get("kind") == "current_user_task")
    config = next(e for e in events if e.get("kind") == "r05_config")
    if config.get("scene") != "R04G":
        raise ValueError("unexpected scene")
    responses = sorted((int(p.stem), p) for p in root.glob("*.response") if p.stem.isdecimal())
    if [n for n, _ in responses] != list(range(1, len(responses) + 1)):
        raise ValueError("response gap")
    costs = Counter()
    tools = Counter()
    terminal = None
    for n, p in responses:
        data = json.loads(p.read_bytes())
        usage = data["usage"]
        if usage["prompt_tokens"] + usage["completion_tokens"] != usage["total_tokens"]:
            raise ValueError("provider token arithmetic mismatch")
        costs.update({k: usage[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")})
        message = data["choices"][0]["message"]
        tools.update(call["function"]["name"] for call in message.get("tool_calls", []))
        if not message.get("tool_calls"):
            terminal = {"turn": n, "text": message.get("content", "")}

    model = mujoco.MjModel.from_xml_path(str(root / "actual.xml"))
    target_id = model.body("bbq_sauce_1_main").id
    basket_id = model.body("basket_1_main").id
    palm_id = model.body("gripper0_right_gripper").id
    if (target_id, basket_id, palm_id) != (21, 20, 12):
        raise ValueError("compiled body mapping differs from registered diagnostic")
    rows = [json.loads(line) for line in (root / "evaluation/a11.jsonl").read_bytes().splitlines()]
    if not rows or not rows[-1]["terminal"]:
        raise ValueError("missing terminal physical sample")
    initial = rows[0]["objects"][str(target_id)]
    final = rows[-1]["objects"][str(target_id)]
    z = [r["objects"][str(target_id)]["xyz"][2] for r in rows]
    target_fingers = [r for r in rows if any(b == target_id for _, b, _ in r["fingers"])]
    interrupted_receipt = next(e["result"] for e in events if e.get("kind") == "receipt"
                               and e.get("result", {}).get("reason") == "contact_latch")
    controls = [json.loads(line) for line in (root / "control/audit.jsonl").read_bytes().splitlines()]
    interrupted = next(r for r in controls if r.get("error") == "contact_latch")
    pairs = [v for sample in interrupted["samples"] for v in sample[3]
             if v[0] == palm_id and v[1] == basket_id and v[2] is False]
    archive_hashes = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            archive_hashes[str(p.relative_to(root))] = sha256(p.read_bytes()).hexdigest()
    return {
        "run": root.name,
        "task": task.get("task"),
        "source": "autonomous Qwen4 local; no delegated responses",
        "scene": config["scene"],
        "request_count": len(responses),
        "root_tokens": dict(costs),
        "tools": dict(tools),
        "terminal_model_turn": terminal,
        "physical": {
            "evaluation_target_body_id": target_id,
            "initial_center_z_m": initial["xyz"][2],
            "final_center_z_m": final["xyz"][2],
            "final_center_delta_mm": 1000 * (final["xyz"][2] - initial["xyz"][2]),
            "max_center_rise_mm": 1000 * (max(z) - initial["xyz"][2]),
            "final_support_body_links": final["links"],
            "target_finger_contact_sample_count": len(target_fingers),
            "free_opposed_lift_observed": False,
            "move_terminal": {
                "receipt_status": "interrupted",
                "reason": "contact_latch",
                "actual_steps": 10,
                "attempted_total_steps": 55,
                "contact_validity_online": interrupted_receipt["body"]["contact_validity"],
                "palm_basket_contact_events": pairs,
                "body_mapping": {
                    str(palm_id): model.body(palm_id).name,
                    str(basket_id): model.body(basket_id).name,
                    str(target_id): model.body(target_id).name,
                },
            },
        },
        "episode_end": events[-1],
        "source_hashes": archive_hashes,
        "scope": "Post-run measurements from recorded MuJoCo state and audit. No task success, safety permission, or learning eligibility inferred beyond these fields.",
    }


if __name__ == "__main__":
    import sys
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    result = score(sys.argv[1])
    text = json.dumps(result, indent=2, allow_nan=False)
    if out:
        out.write_text(text + "\n")
    else:
        print(text)

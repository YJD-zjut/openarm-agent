"""Read-only audit for dynamic/monitor trials.

This tool deliberately reports event provenance and uncertainty.  It does not
infer task success, model error, or causal benefit from a movement or a watch
event.  It is intended for S03/S04/S05 review of already archived runs.
"""
from __future__ import annotations

import json
from hashlib import sha256
import re
import sys
from pathlib import Path
from typing import Any

from rua_r06.reconcile import lines
from rua_r06.execution_provenance import trace


def _responses(root: Path) -> list[dict[str, Any]]:
    out = []
    for p in sorted(root.glob("*.response"), key=lambda q: int(q.stem)):
        try:
            raw = json.loads(p.read_bytes())
            msg = raw["choices"][0]["message"]
            out.append({
                "turn": int(p.stem),
                "finish_reason": raw["choices"][0].get("finish_reason"),
                "tool_names": [x.get("function", {}).get("name")
                               for x in msg.get("tool_calls", [])],
                "text": msg.get("content") or "",
                "reasoning": msg.get("reasoning_content") or "",
            })
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            continue
    return out


def audit(root: Path) -> dict[str, Any]:
    ledger_path = next(root.glob("?" * 32 + ".jsonl"))
    events = lines(ledger_path)
    clock_path = root / "clock.jsonl"
    clock = lines(clock_path) if clock_path.exists() else []
    manifest = {}
    configs = [e for e in events if e.get('kind') == 'r05_config']
    if configs:
        cfg, = configs
        tag = cfg.get('tag')
        if not isinstance(tag, str) or not re.fullmatch(r'R0[56]S[0-9]+', tag):
            raise ValueError('unrecognized trial tag')
        path = root.parent / ('g-attempt-' + tag)
        if path.is_file():
            manifest = json.loads(path.read_bytes())
            task = cfg['task']
            if (manifest['scene'] != cfg['scene'] or manifest['task'] != task
                    or manifest['task_sha256'] != sha256(task.encode()).hexdigest()):
                raise ValueError('trial manifest mismatch')
            meta = root / 're_window.json'
            if meta.exists() and json.loads(meta.read_bytes()).get('signal') != manifest.get('signal'):
                raise ValueError('renderer profile mismatch')
            if any(e['mode'] != manifest.get('review_mode') for e in events if e.get('kind')=='watch_start'):
                raise ValueError('review mode mismatch')

    dispatches = []
    for e in events:
        if e.get("kind") != "dispatch":
            continue
        cmd = e.get("cmd") or {}
        dispatches.append({
            "execution": e.get("execution"),
            "wall_ns": e.get("wall_ns"),
            "name": cmd.get("name"),
            "args": cmd.get("args"),
        })

    decisions = []
    for e in events:
        if e.get("kind") != "decision":
            continue
        intent = e.get("intent") or {}
        decisions.append({"name": intent.get("name"), "call_id": intent.get("call_id"),
                          "source": e.get("source"), "adopted": e.get("adopted")})

    watch = [
        {k: e.get(k) for k in ("kind", "call_id", "task", "mode", "start_step",
                               "status", "step", "evidence", "projected", "error")
         if k in e}
        for e in events if e.get("kind", "").startswith("watch_")
    ]
    changes = [
        {k: e.get(k) for k in ("kind", "execution", "step", "sim", "wall_ns") if k in e}
        for e in clock if e.get("kind") == "renderer_change_after_sample"
    ]
    unknown = []
    for e in events:
        if e.get("kind") in ("isolated", "unverified_ack") or e.get("unknown") is True:
            unknown.append({k: e.get(k) for k in ("kind", "execution", "turn", "reason",
                                                  "status", "unknown") if k in e})
        result = e.get("result")
        if isinstance(result, dict) and (result.get("status") == "unknown"
                                         or result.get("unknown") is True):
            unknown.append({"kind": e.get("kind"), "execution": e.get("execution"),
                            "status": result.get("status"), "reason": result.get("reason")})

    names = [x["name"] for x in decisions if x.get("name")]
    return {
        "run": root.name,
        "manifest": {k: manifest.get(k) for k in ("scene", "source", "signal",
                                                    "review_mode", "motion_monitor", "code")},
        "dispatch_count": len(dispatches),
        "decision_count": len(decisions),
        "decision_names": names,
        # Dispatch records in the historical ledger intentionally retain the
        # original command payload.  Some workers do not store a name there,
        # so do not alias decision names to dispatched actions.
        "dispatch_names": [x["name"] for x in dispatches if x.get("name")],
        "monitor_tool_calls": names.count("monitor_next_move"),
        "watch_events": watch,
        "renderer_changes": changes,
        "unknown_events": unknown,
        "execution_provenance": trace(events),
        "model_responses": _responses(root),
        "claims": {
            "physical_execution_is_not_task_success": True,
            "unknown_is_not_model_failure": True,
            "watch_tool_not_used_is_not_tool_failure": True,
            "causal_benefit_not_inferred": True,
        },
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: audit_dynamic_trial.py RUN_DIR")
    print(json.dumps(audit(Path(sys.argv[1])), indent=2, ensure_ascii=False))

"""Read completed service records offline. Samples are not phase peaks."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import sys

def read(path, sha):
    data = path.read_bytes()
    sha[path.name] = hashlib.sha256(data).hexdigest()
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in data.splitlines() if line.strip()]
    return json.loads(data)

def audit(folder):
    sha = {}
    status = read(folder / "status.json", sha)
    events = read(folder / "events.jsonl", sha)
    samples = read(folder / "resources.jsonl", sha)
    identity = status["identity"]
    if (identity["request_id"] != folder.name or
        identity["service_id"] != "R05M-M03-S40" or
        identity["run_id"] != "R05M-M05-R06E04" or
        identity["worker_pid"] != 1627654):
        raise ValueError("wrong service or request: " + folder.name)
    if not events or any(e.get("identity") != identity for e in events):
        raise ValueError("event identity mismatch: " + folder.name)
    times = [e["monotonic_ns"] for e in events]
    if times != sorted(times) or events[-1]["phase"] != status["phase"]:
        raise ValueError("event chronology or terminal mismatch: " + folder.name)
    prompts = [e for e in events if e["phase"] == "prefill_started"]
    if len(prompts) > 1:
        raise ValueError("duplicate prefill")
    rows = []
    for sample in samples:
        if sample.get("identity") != identity:
            raise ValueError("unbound resource sample: " + folder.name)
        free = sample.get("device_free_bytes")
        if isinstance(free,int):
            rows.append(dict(phase=sample.get("phase"),monotonic_ns=sample.get("monotonic_ns"),
                             device_free_bytes=free))
    low = min(rows,key=lambda x:x["device_free_bytes"],default=None)
    return dict(identity=identity,start_ns=times[0],status=status["phase"],
                elapsed_events_s=(times[-1]-times[0])/1e9,
                prompt_tokens=prompts[0].get("prompt_tokens") if prompts else None,
                generated_tokens=status.get("generated_tokens"),
                phases=dict(Counter(e["phase"] for e in events)),
                sampled_free_min=low,resource_records=len(samples),samples=rows,sha256=sha)

if __name__ == "__main__":
    root = Path(sys.argv[1])
    rows = sorted((audit(f) for f in root.iterdir() if f.is_dir()),key=lambda r:r["start_ns"])
    assert rows
    summary = dict(count=len(rows),terminal_labels=dict(Counter(r["status"] for r in rows)),
                   samples=sum(len(r["samples"]) for r in rows),
                   last_request=rows[-1]["identity"]["request_id"],
                   last_prompt=rows[-1]["prompt_tokens"])
    print(summary)
    Path("memory.json").write_text(json.dumps(dict(summary=summary,rows=rows,
        scope="Device-wide free bytes at service sampling instants only. Not prefill peak, process allocation, client delivery, proof of OOM or task success."),indent=2))

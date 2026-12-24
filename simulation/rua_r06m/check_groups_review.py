"""Frozen client message replay; no simulation imports or model calls."""
import json, hashlib, sys
from pathlib import Path
from check_groups import compact, restore

root = Path(sys.argv[1])
rows = []
for turn in range(31,38):
    path = root / f"{turn+1}.request.json"
    raw = path.read_bytes()
    message = json.loads(raw)["messages"][-1]
    assert message["role"] == "tool"
    source = json.loads(message["content"])
    old = json.dumps(source, ensure_ascii=False)
    packed = compact(source)
    assert old == json.dumps(source, ensure_ascii=False)
    def unpack(row):
        record = dict(row)
        if "check_groups" in record:
            record["checks"] = restore(record.pop("check_groups"))
        return record
    assert unpack(packed) == source
    assert source["executed"] is False and source["dispatch_authorization"] is None
    assert len(source["checks"]) == 9
    rows.append(dict(turn=turn, sha256=hashlib.sha256(raw).hexdigest(),
                     before=len(old.encode()), after=len(json.dumps(packed,ensure_ascii=False).encode()),
                     grouped="check_groups" in packed, packed=packed))
assert any(r["grouped"] for r in rows)
batch = dict(executed=False, rows=[source, {"error":"invalid_point"},source])
assert [unpack(r) for r in compact(batch)["rows"]] == batch["rows"]
for other in (dict(source,executed=True),dict(source,error="stale_snapshot"),dict(source,checks=[{}])):
    assert compact(other) == other
try:
    restore([dict(details={},index_yaw_deg=[[0,1],[0,2]])])
except ValueError:
    pass
else:
    raise AssertionError("duplicate indices")
summary = dict(run=root.name,grouped=sum(r["grouped"] for r in rows),
               before=sum(r["before"] for r in rows), after=sum(r["after"] for r in rows))
print(summary)
Path("result.json").write_text(json.dumps(dict(summary=summary,rows=rows),indent=2))

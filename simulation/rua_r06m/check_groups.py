"""Lossless grouping of local placement attempts. No execution authority."""
import json


def group_checks(checks):
    if not isinstance(checks, list) or not checks:
        return checks
    groups = {}
    for i, row in enumerate(checks):
        if not isinstance(row, dict) or not {"yaw_delta_deg", "result"} <= row.keys():
            return checks
        details = {k:v for k,v in row.items() if k != "yaw_delta_deg"}
        key = json.dumps(details, sort_keys=True, allow_nan=False)
        group = groups.setdefault(key, dict(details=details, index_yaw_deg=[]))
        group["index_yaw_deg"].append([i, row["yaw_delta_deg"]])
    return list(groups.values())


def restore(groups):
    pairs = [(i, dict(g["details"], yaw_delta_deg=yaw))
             for g in groups for i, yaw in g["index_yaw_deg"]]
    if sorted(i for i,_ in pairs) != list(range(len(pairs))):
        raise ValueError("incomplete_or_duplicate_indices")
    return [row for _,row in sorted(pairs)]


def compact(value):
    """Opt-in adapter at the model boundary; original tool record stays intact."""
    if not isinstance(value, dict) or value.get("executed") is not False or value.get("error"):
        return value
    def pack(row):
        if not isinstance(row, dict) or "checks" not in row or "check_groups" in row:
            return row
        source = row["checks"]
        try:
            grouped = group_checks(source)
            if grouped is source or restore(grouped) != source:
                return row
            candidate = {k:v for k,v in row.items() if k != "checks"}
            candidate["check_groups"] = grouped
            if len(json.dumps(candidate)) < len(json.dumps(row)):
                return candidate
        except (TypeError, ValueError, OverflowError):
            pass
        return row
    if isinstance(value.get("rows"), list):
        return dict(value, rows=[pack(row) for row in value["rows"]])
    return pack(value)

"""Retrospective sampled support evidence. Never an action gate or policy input."""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Sample:
    run: str
    subject: str
    index: int
    time: float
    table: bool | None
    pads: frozenset[str] | None
    other: tuple[str, ...] | None
    xyz: tuple[float, float, float]


def evidence(samples, pad_names):
    """Maximal contiguous spans, not physical success labels. No gap filling."""
    pad_names = frozenset(pad_names)
    if len(pad_names) != 2:
        raise ValueError("two distinct pads required for this adapter")
    spans = []
    prev = None
    for s in samples:
        if (not s.run or not s.subject or type(s.index) is not int or s.index < 0
                or not isfinite(s.time) or len(s.xyz) != 3 or not all(map(isfinite, s.xyz))):
            raise ValueError("invalid sample")
        if s.table is not None and type(s.table) is not bool:
            raise ValueError("invalid support state")
        if s.pads is not None and not s.pads <= pad_names:
            raise ValueError("unrecognized pad")
        if prev is not None:
            if (s.run, s.subject) != (prev.run, prev.subject):
                raise ValueError("mixed run or subject")
            if s.index <= prev.index or s.time <= prev.time:
                raise ValueError("duplicate or reversed sample")
        gap = s.index - prev.index - 1 if prev is not None else 0
        if s.table is None or s.pads is None or s.other is None:
            state = "unknown"
        elif s.other:
            state = "other_contact"
        elif s.table:
            state = "table_with_pad" if s.pads else "table_no_pad"
        elif s.pads == pad_names:
            state = "bilateral_off_table"
        elif s.pads:
            state = "one_pad_off_table"
        else:
            state = "off_table_no_pad"
        if not spans or gap or state != spans[-1]["state"] or (s.pads, s.other, s.table) != (
                prev.pads, prev.other, prev.table):
            first = s
            spans.append(dict(run=s.run, subject=s.subject, state=state, start=s.index,
                              start_s=s.time, missing_before=gap, max_gap_s=None,
                              pads=sorted(s.pads) if s.pads is not None else None,
                              other=s.other, table=s.table))
        row = spans[-1]
        if s.index != first.index:
            row["max_gap_s"] = max(row["max_gap_s"] or 0, s.time - prev.time)
        row.update(end=s.index, end_s=s.time, samples=s.index-first.index+1,
                   elapsed_s=s.time-first.time,
                   delta_m=[a-b for a,b in zip(s.xyz,first.xyz)])
        prev = s
    return spans


def policy_contact(measurement):
    """Use only the actual public contact fields, without simulation identity."""
    contacts = measurement.get("finger_contacts")
    if not isinstance(contacts, dict):
        contacts = {}
    left, right = (contacts.get(k) for k in ("left", "right"))
    state = "unknown"
    if type(left) is bool and type(right) is bool:
        state = "both" if left and right else "one" if left or right else "neither"
    return dict(time=measurement.get("sim_time"), operation=measurement.get("operation_number"),
                pad_contact=state, same_object=None, supported_by_hand=None,
                table_support=None, object_identity=None)

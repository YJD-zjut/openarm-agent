"""Project generated archive hints only. Neither tool grants nor archived data change."""
import json

DUAL = ' Historical dual views via past_view(index) or recall(index): '
SAVED = ' Historical saved keys: '
DETAIL = ' Historical detail receipt indices for recall(index): '
REFS = 'Historical references (not active instructions). Earlier images may be stale. '
READ = 'Use recall(index) for a prior text record. '
LIMITED = 'Only historical reads listed in the tool catalogue are available. No live state or motion. '


def restricted(wire):
    names={t['function']['name'] for t in wire.get('tools', [])}
    return {'past_view','last_receipt'}<=names and names<={
        'past_view','last_receipt','read_asset','query_memory','sensor_history','read_review'}


def project(wire):
    if not restricted(wire):
        return wire
    messages = list(wire['messages'])
    head = messages[0]
    prefix, marker, text = head['content'].partition(DUAL)
    if not marker:
        return wire
    decoder = json.JSONDecoder()
    _, end = decoder.raw_decode(text)
    views, tail = text[:end], text[end:]
    for tag in (SAVED, DETAIL):
        if tail.startswith(tag):
            tail = tail[len(tag):]
            _, end = decoder.raw_decode(tail)
            tail = tail[end:]
    content = prefix + ' ' + LIMITED + 'Historical dual views via past_view(index): ' + views + tail
    messages[0] = dict(head, content=content)
    if len(messages) > 2 and messages[2]['role'] == 'user':
        note = messages[2].get('content')
        if isinstance(note, str) and note.startswith(REFS + READ):
            # Retain the archive delimiter used by directory() and evidence readers.
            messages[2] = dict(messages[2], content=REFS + 'Historical record. ' + note[len(REFS + READ):])
    return dict(wire, messages=messages)

"""Optional Panda view of two disjoint namespaces, never a resolver or a policy.

An address contains the *actual tool and its argument name*. Its values are from
a published directory and the runtime's original view indices, never guessed
from the ordinal of a compacted message or the interrupted motion's last step.
"""
import json


def _calls(messages):
    calls = {}
    last = -1
    for i, m in enumerate(messages):
        if m.get('role') != 'assistant':
            continue
        last = i
        for c in m.get('tool_calls') or ():
            cid = c.get('id')
            if not cid or cid in calls:
                return {}, -1
            calls[cid] = i, c['function']
    return calls, last


def _ids(seq, low):
    return (isinstance(seq, list) and all(type(v) is int and v >= low for v in seq)
            and seq == sorted(set(seq)))


def project(wire, views):
    """Project only the latest listing or failed lookup, leaving actual logs intact.

    views is the runtime's original camera_pair directory, NOT wire offsets.
    No remote call, frame lookup, alias, command suggestion or correctness label.
    """
    if not _ids(views, 0):
        return wire
    tools = {t['function']['name'] for t in wire.get('tools', ())}
    if not {'sensor_history', 'past_view'} <= tools:
        return wire
    ms = wire['messages']
    calls, last = _calls(ms)
    seen = set()
    listing = None
    changes = {}
    for i, msg in enumerate(ms):
        if msg.get('role') != 'tool':
            continue
        cid = msg.get('tool_call_id')
        if cid in seen:
            return wire
        seen.add(cid)
        if cid not in calls:
            continue
        j, fn = calls[cid]
        if fn['name'] not in ('sensor_history', 'past_view') or i <= j:
            continue
        try:
            result = json.loads(msg['content'])
            args = json.loads(fn['arguments'])
        except (KeyError, TypeError, ValueError):
            continue
        if not isinstance(result, dict) or not isinstance(args, dict):
            continue
        is_dir = (fn['name'] == 'sensor_history' and not args
                  and result.get('status') == 'read'
                  and result.get('scope') == 'historical captures'
                  and _ids(result.get('steps'), 1))
        if is_dir:
            listing = result['steps']
        miss = (fn['name'] == 'past_view' and set(args) == {'index'}
                and type(args['index']) is int and args['index'] not in views
                and result.get('status') == 'not_started'
                and result.get('reason') == 'unavailable or invalid reference')
        if (j != last or listing is None or not (is_dir or miss)
                or 'historical_addresses' in result):
            continue
        # Do not infer current availability, visibility or correspondence, even
        # if an integer happens to occur in both sets. Never substitute a query.
        lookup = {'sensor_history': {'step': listing, 'source': 'listed control steps'},
                  'past_view': {'index': views, 'source': 'original message numbers'}}
        data = dict(result, historical_addresses=lookup)
        changes[i] = dict(msg, content=json.dumps(data, separators=(',', ':'), allow_nan=False))
    if not changes:
        return wire
    return dict(wire, messages=[changes.get(i, m) for i, m in enumerate(ms)])


class ArchiveAddresses:
    """Place before PlanReads in the existing opt-in sensor mixin chain."""
    def prepare_context(self, payload, spent):
        wire = super().prepare_context(payload, spent)
        views = [i for i, m in enumerate(self.history) if self.camera_pair(m)]
        changed = project(wire, views)
        if changed is wire:
            return wire
        # Use the existing full Basalt template, same policy as ArchiveContext.
        # Never trigger compression or a smaller fallback allocation to fit hints.
        from r01_v2_count import count
        from harness01.context import compact
        from r04b_window import SLACK, WINDOW, room
        n = count(dict(compact(changed), max_tokens=4096))
        fits = n + 4096 + SLACK <= WINDOW
        self.event('archive_addresses', views=views, selected=fits, prompt_if_used=n)
        return dict(changed, max_tokens=room(n)) if fits else wire

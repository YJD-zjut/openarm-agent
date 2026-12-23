"""Align only a proven permutation of identical rendered tool definitions.

Basalt frontend.stable_tool_order remembers server-local tool order. A fresh
counter subprocess has an empty registry. No text/schema differences tolerated.
"""
import json


def align(wire, local, remote):
    def split(text):
        if text.count('\n<tools>\n') != 1 or text.count('\n</tools>') != 1:
            raise ValueError('renderer mismatch: ambiguous tool block')
        head, block = text.split('\n<tools>\n')
        body, tail = block.split('\n</tools>')
        lines = body.splitlines()
        values = [json.loads(line) for line in lines]
        names = [v['function']['name'] for v in values]
        if len(set(names)) != len(names):
            raise ValueError('renderer mismatch: duplicate tool')
        return head, tail, names, dict(zip(names, lines))
    try:
        a, b = split(local), split(remote)
        if a[:2] != b[:2] or a[3] != b[3]:
            raise ValueError('renderer mismatch: not a tool permutation')
        original = wire['tools']
        by_name = {v['function']['name']: v for v in original}
        if len(by_name) != len(original) or set(by_name) != set(b[2]):
            raise ValueError('renderer mismatch: unbound tool order')
        return dict(wire, tools=[by_name[n] for n in b[2]])
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError('renderer mismatch: invalid tool block') from exc

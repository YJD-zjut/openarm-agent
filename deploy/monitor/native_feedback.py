"""Decode known native calls without deciding their semantic validity.

Opt-in. The existing parser still enforces one call, unique fields, JSON for known
non-string fields, and native turn/role boundaries. Harness validates before any
handler. Unknown fields are retained verbatim, never silently discarded.
"""
from copy import deepcopy


class Parameters(dict):
    def __missing__(self, key):
        return {'type': 'string'}  # Opaque extra field: never interpreted or executed here.


def parse_for_feedback(original, text, tools):
    decoding = deepcopy(tools)
    for tool in decoding:
        p = tool['function']['parameters']
        p['required'] = []  # Semantic missing-field feedback belongs before dispatch.
        p['properties'] = Parameters(p.get('properties', {}))
    return original(text, decoding)

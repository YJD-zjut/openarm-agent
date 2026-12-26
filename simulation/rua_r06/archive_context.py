"""Optional post-isolation context. No access to the physical worker or evaluator."""
import json
from rua_r05.archive_prompt import restricted


def retain(wire, diagnostic):
    if not diagnostic or not restricted(wire):
        return wire
    receipt = diagnostic.get('receipt') or {}
    report = receipt.get('unverified_backend_report') or {}
    evidence = report.get('evidence') or {}
    execution = receipt.get('execution')
    if (not execution or receipt.get('status') != 'unknown'
            or evidence.get('execution') != execution
            or report.get('execution_permission') is not False):
        return wire
    messages = wire['messages']
    if not messages or messages[0].get('role') != 'system':
        return wire
    # Only fields already returned in the isolated receipt. Never infer a final
    # step, a settled body or an object label from a worker-only record.
    note = dict(execution=execution, status='unknown',
                unverified_first_report=evidence.get('reported_first'),
                dispatch_start_step=(receipt.get('physical_feedback') or {}).get('start_step'),
                execution_permission=False)
    tag = '\nHistorical execution boundary (unverified, no new measurement): '
    head = messages[0]
    if tag in head['content']:
        return wire
    text = head['content'] + tag + json.dumps(note, separators=(',', ':'), allow_nan=False)
    text += (' Archive reads cannot confirm the outcome or resume motion. '
             'Reading the same stored step again returns the same capture.')
    return dict(wire, messages=[dict(head, content=text), *messages[1:]])


class ArchiveContext:
    def prepare_context(self, payload, spent):
        wire = super().prepare_context(payload, spent)
        projected = retain(wire, self.diagnostic)
        if projected is wire:
            return wire
        from harness01.context import compact
        from r01_v2_count import count
        from r04b_window import WINDOW, SLACK, room
        n = count(dict(compact(projected), max_tokens=4096))
        fits = n + 4096 + SLACK <= WINDOW
        self.event('archive_boundary', selected=fits, prompt_if_used=n,
                   execution=self.diagnostic['receipt']['execution'])
        return dict(projected, max_tokens=room(n)) if fits else wire

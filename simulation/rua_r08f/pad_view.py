"""Panda read-side comparison: measured pad envelope vs queried historical pixels.

Opt-in. No task constants, object state, contact flags, control or proposed
action. Keep query identity and both times. Old samples need not be current.
"""
import json
import math
from hashlib import sha256
from rua_r08.relations import compare, matching


class Samples:
    """Index legal measurements. An empty view is not evidence of clearance."""
    def __init__(self):
        self.goal = self.source = self.last = None
        self.regions = {}

    def record(self, kind, eid, data):
        if kind in ('current_user_task', 'research_followup'):
            self.goal = eid
            self.regions.clear()
            self.last = None
            if kind == 'research_followup':
                self.source = None
        if kind == 'sample':
            self.source = (data['snapshot_id'], data['state'])
        if kind != 'receipt' or not self.goal:
            return
        r, key = data['result'], data['call_id']
        if self.source and 'visible_region' in r:
            snap, state = self.source
            if (matching(r, state, snap) and r['visible_region'].get('inner_world_min_max_m') is not None):
                if self.regions and next(iter(self.regions.values()))['query']['snapshot_id'] != snap:
                    self.regions.clear()
                self.regions[key] = r
                self.last = None
        if 'execution' not in r:
            return
        self.source = None
        if not self.regions:
            return
        fb = r.get('physical_feedback') or {}
        body = r.get('body') or {}
        if self.last is None:
            first = next(iter(self.regions.values()))
            entry = (first['state_id'], first['measured_sim_s'])
        else:
            old = self.last[1]['body']
            entry = (old['id'], old['time'])
        # Discard the overlay across any unbound, incomplete or non-translation/
        # rotation execution. Does not reject the underlying request.
        if (r.get('status') == 'motion_completed' and body.get('status') == 'confirmed'
                and not body.get('locked', True) and fb.get('request', {}).get('name') == 'move'
                and ((fb.get('accepted') or {}).get('state_id'),fb.get('start_s')) == entry
                and fb.get('end_s') == body['time'] > entry[1]
                and fb.get('end_step') == body['steps'] and r.get('measured_time') == body['time']):
            self.last = key, r
        else:
            self.last = None
            self.regions.clear()

    def evidence(self, wire, goal, state, packet):
        if not self.last or not goal or goal != self.goal:
            return
        key, result = self.last
        body = result['body']
        if (state.get('locked', True) or state.get('status') != 'confirmed'
                or any(body[k] != state[k] for k in ('id','time','steps','eef','quat','gap_m'))
                or int(packet['steps']) != body['steps'] or float(packet['time']) != body['time']
                or packet['eef'].tolist() != body['eef'] or packet['quat'].tolist() != body['quat']):
            return
        # Only use authentic tool receipts still present in this exact inference.
        # No recovery of hidden inputs from a compressed context or another goal.
        tools = {}
        for m in wire['messages']:
            if m['role'] != 'tool':
                continue
            k = m['tool_call_id']
            if k in tools and (k == key or k in self.regions):
                return
            tools[k] = m.get('content')
        if key not in tools:
            return
        sent = json.loads(tools[key])
        if (not isinstance(sent, dict) or sent.get('execution') != result['execution']
                or sent.get('body') != body or sent.get('physical_feedback') != result['physical_feedback']):
            return
        reads = [(k,v) for k,v in self.regions.items() if k in tools and json.loads(tools[k]) == v]
        if not reads:
            return
        hand = json.loads(str(packet['hand']))
        if hand['time'] != body['time'] or not math.isfinite(hand['time']):
            return
        view = compare(hand, reads, spans=True)
        if not view:
            return
        sample = reads[0][1]
        return dict(measured_execution=result['execution'], step=body['steps'], now_s=body['time'],
                    measured_pad_outer_world_mm=view['pad_outer_world_mm'],
                    prior_snapshot=sample['query']['snapshot_id'], prior_sample_s=sample['measured_sim_s'],
                    columns=['source_call','camera','pixel_u','pixel_v','x_mm','y_mm','z_mm'],
                    rows=[r[:4]+span[1:] for r,span in zip(view['rows'],view['axis_overlap_mm']['rows'],strict=True)],
                    meaning='Current finger-pad envelope vs PRIOR visible interiors IF unchanged. '
                            'World axes: negative = separated by that many mm, positive = overlap length. '
                            'Not identity, contact, object extent or proof the scene stayed still.')


def add(wire, view):
    note = dict(role='user',content='Measured geometry comparison. '+json.dumps(
        view,separators=(',',':'),allow_nan=False))
    return dict(wire,messages=[*wire['messages'],note])


class MeasuredPads:
    def event(self,kind,**data):
        eid = super().event(kind,**data)
        if not hasattr(self,'_pad_samples'):
            self._pad_samples = Samples()
        try:
            self._pad_samples.record(kind,eid,data)
        except (TypeError,ValueError,KeyError,IndexError,AttributeError) as err:
            self._pad_samples = Samples()
            super().event('pad_view_missing',reason=type(err).__name__)
        return eid

    def prepare_context(self,payload,spent):
        wire = super().prepare_context(payload,spent)
        if (self.readonly or self.unknown or self.diagnostic or self.log.inflight or
                not self.active_task_event or not getattr(self,'_pad_samples',None)):
            return wire
        try:
            view = self._pad_samples.evidence(wire,self.active_task_event,self.current(),self.arm.data)
            if not view:
                return wire
            expanded = add(wire,view)
        except (TypeError,ValueError,KeyError,IndexError,AttributeError) as err:
            self.event('pad_view_missing',reason=type(err).__name__)
            return wire
        from harness01.context import compact
        from r01_v2_count import count
        from r04b_window import room,SLACK,WINDOW
        n = count(dict(compact(expanded),max_tokens=4096))
        fits = n+4096+SLACK <= WINDOW
        self.event('pad_view',task=self.active_task_event,prompt=n,selected=fits,view=view,
                   message_sha=sha256(expanded['messages'][-1]['content'].encode()).hexdigest())
        return dict(expanded,max_tokens=room(n)) if fits else wire

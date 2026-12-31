"""Isolated R08 simulation candidate. No changes to Sim or its protection."""
from collections import deque
from plan import PADS
from rua_r05m.simple_framework import SimpleBody


class GuardedLower:
    """Stop advancing a registered lower reference at measured support.

    Read the same allowed-payload contacts used by the native release check.
    No new goal, contact permission, automatic release or recovery action.
    Sim.move still checks the original path and tracking to the original goal;
    Sim.step integrates and checks every sample, including the full dwell.
    A first contact can inhibit further compression. It cannot prove support.
    """
    _descent = None

    def move(self, q, f, label):
        p = self.planner
        if label != 'lower' or not (p.payload and p.support and p.allowed) or self.locked:
            return super().move(q, f, label)
        assert self._descent is None
        record = dict(start_s=float(self.d.time), requested_rad=q.tolist(), held=None)
        self._descent = dict(previous=self.d.ctrl[8:15].copy(), evidence=record)
        try:
            return super().move(q, f, label)
        finally:
            self._descent = None
            record.update(end_s=float(self.d.time), command_end_rad=self.d.ctrl[8:15].tolist(),
                          measured_end_rad=self.d.qpos[9:16].tolist(), locked=bool(self.locked))
            # Never use an earlier stage as evidence if planning failed before motion.
            if self.stages and self.stages[-1]['label'] == label and (
                    self.stages[-1]['initial_time'] == record['start_s']):
                self.stages[-1]['support_reference'] = record


class LimitOnContact(GuardedLower):
    def _integrate(self):
        state = self._descent
        if state is not None:
            row = state['evidence']
            reference = self.d.ctrl[8:15]
            # Reading the registered pair only. A contact with any other
            # object cannot authorize this operation or remove a protection.
            if row['held'] is None and (PADS | {'front_table'}) <= self.touch():
                row['held'] = dict(time_s=float(self.d.time),
                                   previous_rad=state['previous'].tolist(),
                                   pending_rad=reference.tolist(),
                                   measured_rad=self.d.qpos[9:16].tolist())
            if row['held'] is not None:
                reference[:] = state['previous']
            else:
                state['previous'][:] = reference
        return super()._integrate()


class SupportBody(LimitOnContact, SimpleBody):
    pass


class ContactClock(GuardedLower, SimpleBody):
    """Advance at most one checked reference on a clear, opposed sample.

    Preserve the entire native stationary dwell after the last advance, even
    if a transient geometric touch cleared. The pending samples are a finite
    FIFO of the original nominal path. Never advance through support, skip
    ahead, issue a fresh movement or change the grip. Any exception escapes.
    """
    def _tick(self):
        state = self._descent
        reading = self.touch()
        supported = 'front_table' in reading
        opposed = PADS <= reading
        advance = bool(state['queue']) and opposed and not supported
        ev = state['evidence']
        flag = (supported, opposed, advance)
        if state.get('flag') != flag:
            ev.setdefault('transitions', []).append(dict(time_s=float(self.d.time),
                supported=supported, opposed=opposed, advance=advance,
                remaining=len(state['queue'])))
            state['flag'] = flag
        if advance:
            state['previous'] = state['queue'].popleft()
        elif ev['held'] is None:
            ev['held'] = dict(time_s=float(self.d.time),previous_rad=state['previous'].tolist(),
                              pending_rad=state['queue'][0].tolist(),
                              measured_rad=self.d.qpos[9:16].tolist())
        self.d.ctrl[8:15] = state['previous']
        super().step(1)
        return advance

    def step(self, n):
        state = self._descent
        if state is None or n == 0:
            return super().step(n)
        stage = self.stages[-1]
        if stage['label'] != 'lower' or self.cfg.get('latency_steps', 0):
            raise ValueError('unexpected_lower_clock')
        queue = state.setdefault('queue',deque())
        if n == 1:  # one actual command from Sim.move
            queue.append(self.d.ctrl[8:15].copy())
            self._tick()
            return
        if not queue:
            return super().step(n)
        # The native dwell is not spent on motion. Each reset consumes a
        # different queued sample; absent progress the original dwell expires.
        quiet = 0
        elapsed = 0
        while quiet < n:
            if not queue:
                super().step(n-quiet)
                elapsed += n-quiet
                break
            quiet = 0 if self._tick() else quiet+1
            elapsed += 1
        state['evidence'].update(remaining=len(queue), native_dwell_steps=n,
                                 extra_steps=elapsed-n)

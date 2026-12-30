"""Isolated R08 simulation candidate. No changes to Sim or its protection."""
from plan import PADS
from rua_r05m.simple_framework import SimpleBody


class LimitOnContact:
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

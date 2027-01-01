"""Isolated OpenArm preview. Complete a miss with *seeds*, never an action."""
from rua_r08m.foundation.native import query_state
from rua_r08m.foundation.upstream import Chain


class Fill:
    def prepare_grasp_preview(self, *args, **kw):
        run = super().prepare_grasp_preview
        # General.preview alone enters this branch, with its current visible
        # patch. Don't broaden explicit search budgets or unbound queries.
        if (args or set(kw) - {'item','alternatives','destination'} or
                kw.get('alternatives') is not True or kw.get('item') is None):
            return run(*args, **kw)
        before = query_state(self)
        offset = len(self.candidates)
        try:
            return run(**kw)
        except ValueError as exc:
            if (str(exc) != 'candidate_search_exhausted' or self.locked or
                    self.plans or self.view_plans or not self.snap or
                    before != query_state(self) or self.planner.payload is not None or
                    self.planner.allowed is not None):
                raise
            tried = self.candidates[offset:]
            if not tried or any(r['snapshot_id'] != self.snap or r['rejected'] is None
                                or r['stage']=='clear' for r in tried):
                raise
        # Recheck live camera binding. Bound.preview's scratch plans and
        # restore-on-error remain in force. This pass has a finite KDL bank.
        self.current(before[0])
        return self._preview_search(None, 90, kw['item'], True, kw.get('destination'),
                                    proposals=Chain(self.m).solutions)

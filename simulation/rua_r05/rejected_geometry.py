"""Diagnostic only. Enrich an unstarted absolute point request using live depth."""
from r03_plan import predict


def estimate(session, args):
    state = session.current()
    snap = session.snapshot
    if (session.unknown or state.get('locked') is not False or
            state.get('status') != 'confirmed' or not snap or
            snap['state_id'] != state['id'] or 'agentview_z' not in session.arm.data):
        return None
    # Only the implicit-current-rotation case. Never resolve a different pose.
    if not isinstance(args, dict) or set(args) - {'xyz_m', 'motion_criteria'}:
        return None
    goal = dict(xyz=args['xyz_m'], quat=state['quat'])
    packet = session.arm.data
    pred = predict(session.arm.run/'actual.xml', packet, packet['arm_q'], goal, locate=True)
    return dict(source='static estimate for prior requested point with current orientation; no motion',
                snapshot=snap['snapshot_id'], target=goal, limits=pred['limits'],
                **{k:pred[k] for k in ('samples','expected','peak','end','overlap_location')})


class RejectedGeometry:
    def actor(self, cid, name, a):
        outer = getattr(self, '_geometry_call', None)
        self._geometry_call = (cid, name, a)
        try:
            return super().actor(cid, name, a)
        finally:
            self._geometry_call = outer

    def feedback(self, cid, result):
        ctx = getattr(self, '_geometry_call', None)
        if (ctx and ctx[:2] == (cid, 'lower_until_support') and
                result.get('status') == 'not_started' and not result.get('execution') and
                result.get('reason') == 'requires descending held motion from air'):
            try:
                info = estimate(self, ctx[2])
            except (KeyError, ValueError, TypeError, OSError, RuntimeError) as exc:
                self.event('rejected_geometry_unavailable', call_id=cid, error=str(exc))
            else:
                self.event('rejected_geometry', call_id=cid, diagnostic=info)
                if info is not None:
                    result = dict(result, diagnostic=info)
        return super().feedback(cid, result)

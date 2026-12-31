"""Optional read-only disclosure of the motion sampler's projection scope.

Use before Latest and any HistoryGallery in the Panda policy MRO. This is
a projection of a result only; the controller receipt and images do not
change. Only the actual next accepted wire can establish delivery.
"""


def describe(window, task, call_id, result):
    if not isinstance(window, dict) or not isinstance(result, dict):
        return result
    if (not task or not call_id or task != window.get('task')
            or call_id != window.get('call_id') or window.get('projected') is not True
            or not window.get('execution') or window['execution'] != result.get('execution')
            or result.get('status') != 'motion_completed' or 'motion_images' in result):
        return result
    start, end = window.get('start'), window.get('end')
    steps, stages = window.get('seen'), window.get('stages')
    if (type(start) is not int or type(end) is not int or result.get('steps') != end
            or not isinstance(steps, list) or not steps
            or any(type(k) is not int or not start < k <= end for k in steps)
            or steps != sorted(set(steps)) or not isinstance(stages, list) or not stages
            or not isinstance(stages[-1],dict) or stages[-1].get('step') != steps[-1]):
        return result
    return dict(result, motion_images=dict(recorded_steps=list(steps),
                automatic_projection_step=steps[-1], scope='Samples during this command only.'))


class WindowCoverage:
    """No file I/O, image replacement, question, suggested step, or answer."""
    def event(self, kind, **data):
        result = super().event(kind, **data)
        if kind == 'latest_window':
            self._sampled_window = data
        return result

    def actor(self, cid, name, args):
        self._sampled_window = None
        result = super().actor(cid, name, args)
        window = self._sampled_window
        self._sampled_window = None
        if not window or not getattr(self, 'extra', None) or getattr(self, 'unknown', False):
            return result
        return describe(window, getattr(self, 'active_task_event', None), cid, result)

"""Opt-in parent feedback. No access to actuator, evaluator, or task semantics."""
from r04_workspace import Workspace


def scoped(result):
    parts=result.get('components') or ()
    error=(result.get('output') or {}).get('error') if isinstance(result.get('output'),dict) else None
    status=result.get('status')
    if not parts:
        if status=='not_started' and error=='unsafe concurrent actions' and not result.get('execution'):
            return dict(result,batch_feedback=dict(dispatched=False,
                reason='Batch rejected before dispatch. Only compatible independent reads may share a response. Submit a state change or observation refresh separately.'))
        return result
    if not all('call_id' in p and 'tool' in p for p in parts):return result
    writes=[c for c in parts if c.get('execution')]
    if not writes:return result
    # Keep the original last-subcall contract. Never infer holding or goal success.
    states={c['status'] for c in parts}
    if 'unknown' in states or status=='unknown':summary='unknown'
    elif 'interrupted' in states or status=='interrupted':summary='interrupted'
    elif error or status in ('partial','not_started') or states-{'motion_completed','read'}:summary='partial'
    elif all(c['status']=='motion_completed' for c in writes):summary='reported_motion_completed'
    else:summary='unresolved'
    return dict(result,composition=dict(execution_summary=summary,last_child_status=parts[-1]['status'],
        execution_ids=[c['execution'] for c in writes],scope='Recorded dispatches, not task success. A final read does not undo motion.'))


class Feedback(Workspace):
    def feedback(self,cid,result):
        return super().feedback(cid,scoped(result))

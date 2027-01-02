"""Display committed data and actual child receipts, never issue a second call."""
from .cell_view import exact


def display(b,out,saved,variables,written):
    """Use the original OpenArm component identity and exact alias semantics.

    Do not turn a display into the return value or an implicitly saved result.
    An explicit result remains the requested summary. After an exception,
    surface completed child evidence even though the data transaction aborted.
    """
    target=out.pop('display_target',None)
    if target and written and not out.get('error') and 'state_error' not in out:
        key=target['name']
        if target['space']=='saved' and key in written:
            out['display']=dict(**target,value=saved[key])
        elif target['space']=='variable' and key in variables and key not in out.get('not_persisted',[]):
            out['display']=dict(**target,value=variables[key])
    if out.get('result') is not None:return
    shown=out.get('display',{})
    for row,(cid,reply) in zip(b.trail,b.replies,strict=True):
        if row['call_id']!=cid or row['status']!=reply['status'] or row['execution']!=reply.get('execution'):
            raise ValueError('unbound component')
        if reply['status'] not in ('read','motion_completed'):continue
        # Exact data may be historical, so equality is compression only, not
        # a source claim. Never treat agent output as an execution receipt.
        if 'value' in shown and exact(shown['value'],reply):
            row['result_equals_display']=True
        else:
            row['result']=reply

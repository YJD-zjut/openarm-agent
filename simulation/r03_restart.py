"""Fresh reader process reconciles a completed execution; no actuator imports."""
import sys,json
from pathlib import Path
def reconcile(events,ref,live):
    def one(kind,field,value):
        items=[e for e in events if e['kind']==kind and e.get(field)==value]
        if len(items)!=1:raise ValueError('missing or ambiguous '+kind)
        return items[0]
    ex=one('execution','id',ref)
    decision=one('decision','id',ex['decision'])
    one('dispatch','execution',ref)
    receipt=one('receipt','call_id',decision['intent']['call_id'])['result']
    boundary=one('boundary','execution',ref)['proof']
    if (receipt.get('execution')!=ref or receipt['status']!='motion_completed'
        or boundary['status']!='segment_finished' or boundary['execution']!=ref
        or live['locked'] or live['status']!='confirmed'
        or any(live[k]!=receipt['body'][k] for k in ('id','steps','time','eef','gap_m','contact_checks'))):
        raise ValueError('unreconciled')
    return dict(execution=ref,step=live['steps'],action='retain actual effect; no replay')
if __name__=='__main__':
    x=json.load(sys.stdin)
    print(json.dumps(reconcile(list(map(json.loads,Path(x['ledger']).read_text().splitlines())),x['execution'],x['live'])))

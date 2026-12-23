"""Replay actual immutable C26 terminal plus foreign-identity negative controls."""
import copy,json,os
from pathlib import Path
from rua_r05m.session_binding import check_progress

def main(root,expected):
    root=Path(root);state=json.loads((root/'terminal.json').read_text());identity=json.loads((root/'accepted.json').read_text())['identity'];original=check_progress(state,identity)
    variants={}
    for field in ('service_id','bridge_id','run_id','request_id','worker_pid','gpu','model_revision'):
        x=copy.deepcopy(state);old=x['cancelled']['identity'][field];x['cancelled']['identity'][field]=old+1 if type(old) is int else old+'-foreign';variants[field]=x
    missing=copy.deepcopy(state);del missing['cancelled']['identity'];variants['missing_identity']=missing
    different=copy.deepcopy(state);different['cancelled']['request_id']='foreign';variants['outer_request_id']=different
    accepted=[];rejected=[]
    for name,x in variants.items():
        try:check_progress(x,identity)
        except ValueError:rejected.append(name)
        else:accepted.append(name)
    out=dict(contributor='Monitor',original_terminal_accepted=True,negative_controls=len(variants),wrong_terminals_accepted=accepted,wrong_terminals_rejected=rejected,original_progress_phase=original['phase'],actual_cancel_identity=identity,model_calls=0,physical_integrations=0,scope='Pure consumer validation of actual C26 terminal plus synthetic altered cancel identity. No assertion that server emitted a wrong identity or wrong process was killed. Acceptance cannot deliver model output or dispatch an action; it can lose cancellation provenance/mark an unrelated terminal as unresolved.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2))
    assert (len(accepted)==len(variants)) if expected=='accepted' else (not accepted)
    print('consumer cancellation identity negative controls',expected)

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])

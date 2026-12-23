"""Actual imported common-consumer check against fixed C26, no HTTP."""
import json,sys,tarfile,copy
from rua_r05m.session_binding import check_progress
with tarfile.open(sys.argv[1]) as t:
 state=json.load(t.extractfile('terminal.json'))
 identity=json.load(t.extractfile('accepted.json'))['identity']
assert check_progress(state,identity)==state['progress']
rejected=[]
cases={}
for k,v in identity.items():
 wrong=copy.deepcopy(state)
 wrong['cancelled']['identity'][k]=v+1 if type(v) is int else v+'wrong'
 cases[k]=wrong
wrong=copy.deepcopy(state);del wrong['cancelled']['identity'];cases['missing']=wrong
wrong=copy.deepcopy(state);wrong['cancelled']['request_id']='wrong';cases['outer']=wrong
for k,w in cases.items():
 try:check_progress(w,identity)
 except ValueError:rejected.append(k)
assert len(rejected)==9
print(json.dumps(dict(original=True,rejected=rejected),indent=2))

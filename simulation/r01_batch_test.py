import json
from copy import deepcopy
from r01_a11 import validate_batch
p='runs/2b2a9fd794a046f2bbd95e65839b179f/1.response'
c=json.load(open(p))['choices'][0]
snapshot=json.loads(c['message']['tool_calls'][0]['function']['arguments'])['snapshot_id']
r=validate_batch(c,dict(snapshot_id=snapshot))
assert len(r)==2 and all(x[1]=='surface_point' for x in r)
for bad in ('move','observe','stale','duplicate','badargs'):
 x=deepcopy(c); calls=x['message']['tool_calls']
 if bad in ('move','observe'):calls[1]['function']['name']=bad
 if bad=='stale':calls[1]['function']['arguments']='{"snapshot_id":"old"}'
 if bad=='duplicate':calls[1]['id']=calls[0]['id']
 if bad=='badargs':calls[1]['function']['arguments']='[]'
 try:validate_batch(x,dict(snapshot_id=snapshot))
 except ValueError:continue
 raise AssertionError(bad)
print('B6 real two-read response accepted; mixed, stale, duplicate and invalid arguments rejected')

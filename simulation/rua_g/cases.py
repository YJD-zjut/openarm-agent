"""GS16–21 offline spot checks, after gs.py."""
import gzip,json
from pathlib import Path
from unittest.mock import patch
import r03g_live as live
if not __debug__:raise RuntimeError('enable assertions')
def scan(tag):
    return list(map(json.loads,gzip.open(Path('r03c_data')/tag/'a11.jsonl.gz')))
a=scan('GS18')
t=[x for x in a if x['terminal']]
part=a[a.index(t[-2]):]
assert all(not x['objects']['19']['links'] and {g>=16 for g,k,ok in x['fingers'] if ok and k==19 and 14<=g<=17}=={True,False} for x in part)
print('GS18 air',len(part),'delta mm',[1000*(x-y) for x,y in zip(t[-1]['objects']['19']['xyz'],t[-2]['objects']['19']['xyz'])])
r=next(x for x in scan('GS20') if x['error'])
print('GS20 first fault',r['index'],r['error'],r['fingers'])
with patch.object(live,'request') as send:
    try:live.first(None,{'messages':[{'content':''},{}]},dict(capture_step=81),1,0)
    except NameError as e:print('cf8a213 first',str(e),'sent',send.call_count)
    else:raise AssertionError('unexpected change at fixed commit')

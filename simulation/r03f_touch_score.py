"""Use only previously completed segments from the historic diagnosis for matching."""
from r03f_evidence import events,root
from r03f_contact_read import describe
from r03f_balance import check
import json,sys

def verify(tag,hist):
    row,=[r for r in events(tag) if r.get('call_id')=='touch' and r['kind']=='receipt']
    assert row['result']['status']=='motion_completed'
    def cmd(t):
        c,=[x for x in map(json.loads,(root/t/'control/audit.jsonl').read_bytes().splitlines()) if (x['cmd'] or {}).get('until_support')]
        assert c['receipt']['status']=='segment_finished' and not c['error'] and not c['errors']
        return c['cmd']
    assert cmd(tag)==cmd(hist)
    describe(tag)
    check(tag,hist,prefix=True)

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    for t,h in zip(sys.argv[1::2],sys.argv[2::2],strict=True):verify(t,h)

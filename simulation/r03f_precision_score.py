import sys,json
from r03f_evidence import events,root
from r03f_contact_read import describe
from r03f_balance import check
from r03f_precision import probe_criteria

def compare(tag,base):
    def command(t):
        a=json.loads((root/t/'control/audit.jsonl').read_bytes().splitlines()[-1])
        return a['cmd'],a['receipt']['execution']
    cmd,ex=command(tag)
    assert cmd==command(base)[0]
    v=json.loads((root/tag/'touch-criteria.json').read_bytes())
    assert v['key'][0]==ex and v['criteria']==probe_criteria(cmd)
    e=events(tag)
    assert not e[-1]['unknown']
    check(base,tag,prefix=True)
    check(tag,tag)
    describe(tag)
    print('paired',base,tag,e[-1],v)

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    compare(sys.argv[1],sys.argv[2])

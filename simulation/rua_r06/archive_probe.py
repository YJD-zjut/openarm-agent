"""D014: one next-decision counterfactual per archived context. No tool execution."""
from pathlib import Path
import hashlib
import json
import sys
from rua_r06.archive_context import retain
from rua_r06.reconcile import check,lines
from rua_r06.quarantine import audit_tail
from rua_r05.memory_delivery import audit
from r01_v2_agent import send_http
from r01_v2_count import count,usage
from r04b_window import room


def run(root, out):
    check(root.name=='8de830802ad044c99499c73d6fe66ac4','S023')
    events=lines(next(root.glob('?'*32+'.jsonl')))
    tail=audit_tail(events,lines(root/'control/audit.jsonl'))
    diagnostic,=[e for e in events if e['kind']=='isolated']
    check(diagnostic['receipt']['execution']==tail['unknown'],'boundary')
    check(audit(root,66)['selected']==0,'memory')
    out.mkdir()
    for n in (51,55,65):
        raw=(root/f'{n}.wire').read_bytes()
        event,=[e for e in events if e['kind']=='preflight' and e['turn']==n]
        check(hashlib.sha256(raw).hexdigest()==event['wire'],'original')
        original=json.loads(raw)
        check(b'release support lost' not in raw and b'"sensor_history"' in raw,'condition')
        changed=retain(original,diagnostic)
        check(changed!=original and changed['messages'][1:]==original['messages'][1:],'projection')
        # Match the original context budget policy including the output reserve.
        size=count(dict(changed,max_tokens=4096))
        check(room(size)>=4096,'room')
        data=json.dumps(dict(changed,max_tokens=room(size))).encode()
        (out/f'{n}.wire').write_bytes(data)
        status,reply=send_http(data,float('inf'),timeout=None)
        (out/f'{n}.response').write_bytes(reply)
        check(status==200,'service')
        result=json.loads(reply)
        tokens=usage(size,result,output_limit=room(size))
        msg=result['choices'][0]['message']
        print(n,tokens,[x['function']['name'] for x in msg.get('tool_calls') or []],
              (msg.get('content') or '')[:100],flush=True)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))

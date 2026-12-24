"""Read-only reconstruction of tried XY points, tied to the original snapshot."""
from pathlib import Path
from collections import Counter
import hashlib,json,sys
from rua_r06m.relative_placement import relative_placement

def audit(root):
    rows=[]
    seen={}
    ids=set()
    for path in sorted(root.glob('*.response.json'),key=lambda x:int(x.name.split('.')[0])):
        turn=int(path.name.split('.')[0])
        raw=path.read_bytes()
        answer=json.loads(raw)
        for choice in answer.get('choices') or []:
            for call in choice['message'].get('tool_calls') or []:
                if call['function']['name']!='check_placement':
                    continue
                if call['id'] in ids:
                    raise ValueError('ambiguous call identity')
                ids.add(call['id'])
                row=dict(turn=turn,call=call['id'],response_sha=hashlib.sha256(raw).hexdigest(),status='next_input_missing')
                rows.append(row)
                req=root/f'{turn+1}.request.json'
                if not req.exists():
                    continue
                data=req.read_bytes()
                row['request_sha']=hashlib.sha256(data).hexdigest()
                messages=json.loads(data)['messages']
                matches=[m for m in messages if m['role']=='tool' and m.get('tool_call_id')==call['id']]
                if not matches:
                    row['status']='receipt_not_present'
                    continue
                msg,=matches
                value=json.loads(msg['content'])
                if value.get('error'):
                    row['status']=value['error']
                    continue
                args=json.loads(call['function']['arguments'])
                xy=[args['x_m'],args['y_m']]
                assert value['snapshot_id']==args['snapshot_id'] and xy==value['geometry']['requested_xy']
                assert value['executed'] is False and value['dispatch_authorization'] is None
                g=relative_placement(value)['relative_geometry']
                key=(value['snapshot_id'],value['operation_number'],value['sim_s'],*xy)
                margin=g['high_low_wrist_bound_margin_m']
                row.update(status='present',snapshot=key[0],operation=key[1],sim_s=key[2],xy=xy,
                    earlier_same_query=seen.get(key),nominal_clear=value['nominal_route_found'],
                    negative_bound=[v<0 for v in margin],margin_m=margin,
                    first_rejections=dict(Counter(x['result'] for x in value['checks'])))
                seen.setdefault(key,turn)
    valid=[r for r in rows if r['status']=='present']
    return dict(run=root.name,summary=dict(calls=len(rows),present=len(valid),
        repeated_same_state=[r['turn'] for r in valid if r['earlier_same_query'] is not None],
        nominal_clear=[r['turn'] for r in valid if r['nominal_clear']],
        negative_high=[r['turn'] for r in valid if r['negative_bound'][0]],
        negative_low_only=[r['turn'] for r in valid if r['negative_bound']==[False,True]],
        neither_negative=[r['turn'] for r in valid if not any(r['negative_bound'])]),
        rows=rows,scope='Client next input only. No inference of consumption, intent, physical impossibility or release. Exact XY equality on one snapshot, operation and sim time; single previews only.')

if __name__=='__main__':
    report=audit(Path(sys.argv[1]))
    print(report['summary'],flush=True)
    Path(sys.argv[2]).write_text(json.dumps(report,indent=2))

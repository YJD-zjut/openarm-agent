"""Offline actual tool-use and effective-input audit. No behavioral score."""
import json
from pathlib import Path

OPTIONAL={'save_asset','read_asset','remember_experience','query_memory',
          'schedule_review','read_review','sensor_history','workspace'}

def audit(run):
    root=Path(run)
    requests={};responses={}
    for f in root.glob('*.wire'):
        if f.stem.isdecimal():requests[int(f.stem)]=json.loads(f.read_bytes())
    for f in root.glob('*.response'):
        if f.stem.isdecimal():responses[int(f.stem)]=json.loads(f.read_bytes())
    rows=[]
    for turn,q in sorted(requests.items()):
        offered={t['function']['name'] for t in q.get('tools',[])}
        reply=responses.get(turn)
        calls=[]
        if reply:
            for choice in reply.get('choices',[]):
                for call in choice.get('message',{}).get('tool_calls',[]) or []:
                    name=call.get('function',{}).get('name')
                    if name in OPTIONAL:
                        calls.append(dict(id=call.get('id'),name=name,
                                          arguments=call['function'].get('arguments'),
                                          offered=name in offered))
        rows.append(dict(turn=turn,offered=sorted(offered&OPTIONAL),
                         response_available=reply is not None,calls=calls))
    return dict(run=root.name,turns=rows,
                selected_calls=sum(len(r['calls']) for r in rows),
                interpretation='Offered and selected only. Tool receipt, effective input, validity and physical benefit require separate evidence.')

if __name__=='__main__':
    import sys
    print(json.dumps(audit(sys.argv[1]),indent=2))

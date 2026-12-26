"""Keep unresolved execution identity visible across archive-only calls."""
import json
from rua_r05.archive_prompt import restricted


def project(wire,diagnostic):
    if not diagnostic or not restricted(wire):return wire
    r=diagnostic.get('receipt') or {}
    key=r.get('execution')
    if r.get('status')!='unknown' or not isinstance(key,str) or not key:return wire
    ms=wire['messages']
    if not ms or ms[0]['role']!='system':return wire
    # Only local state, never render backend text or model-supplied tool fields as instructions.
    if not key.isascii() or not key.replace('/','').isalnum():return wire
    label='\nUnresolved dispatch '+key+': outcome unknown, stop unconfirmed, no writes. Historical frames may predate later motion. No receipt does not imply no motion.'
    if label in ms[0]['content']:return wire
    return dict(wire,messages=[dict(ms[0],content=ms[0]['content']+label),*ms[1:]])


class RetainLock:
    def indexed(self,wire):
        return project(super().indexed(wire),self.diagnostic)


def replay(root):
    from r01_v2_count import count
    from harness01.context import compact
    ledger=list(map(json.loads,next(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    diagnostic=None
    for event in ledger:
        if event['kind']=='isolated':diagnostic=event
        if not diagnostic or event['kind']!='preflight':continue
        i=event['turn']
        wire=json.loads((root/f'{i}.wire').read_bytes())
        changed=project(wire,diagnostic)
        assert changed is not wire and changed['messages'][1:]==wire['messages'][1:]
        old,new=[count(dict(compact(x),max_tokens=4096)) for x in (wire,changed)]
        assert old==event['flat']
        print(i,diagnostic['receipt']['execution'] in json.dumps(wire['messages']),old,new)


if __name__=='__main__':
    import sys
    from pathlib import Path
    replay(Path(sys.argv[1]))

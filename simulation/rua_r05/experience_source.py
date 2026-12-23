"""Explicit offline copy of delivered native feedback into raw Memory.

No evaluator input, success label, automatic knowledge promotion or action replay.
This is researcher extraction of an Agent's original experience, not autonomous
selection of what to learn. Existing online Memory remains opt-in and unchanged.
"""
import json
from hashlib import sha256
from pathlib import Path


def delivered(root, turn, call_id):
    root = Path(root)
    if type(turn) is not int or turn < 1 or not isinstance(call_id, str) or not call_id:
        raise ValueError('explicit original turn and call identity required')
    ledgers = list(root.glob('?'*32+'.jsonl'))
    if len(ledgers) != 1:
        raise ValueError('ambiguous source ledger')
    ledger = ledgers[0].read_bytes()
    events = [json.loads(line) for line in ledger.splitlines()]
    if not events or events[-1]['kind'] != 'end' or events[0].get('body') != 'Panda.sim':
        raise ValueError('closed Panda episode required')
    hashes = {ledgers[0].name: sha256(ledger).hexdigest()}
    def load(name):
        raw = (root/name).read_bytes()
        hashes[name] = sha256(raw).hexdigest()
        return json.loads(raw)
    wire, response = load(f'{turn}.wire'), load(f'{turn}.response')
    after, accepted = load(f'{turn+1}.wire'), load(f'{turn+1}.response')
    for n in (turn, turn+1):
        pre = [e for e in events if e['kind']=='preflight' and e['turn']==n]
        if len(pre)!=1 or pre[0]['wire'] != hashes[f'{n}.wire']:
            raise ValueError('unbound source wire')
        # A saved request/response is not by itself evidence that the runtime
        # accepted that exchange. Delivery events bind the exact wire hash.
        position=next(i for i,e in enumerate(events) if e is pre[0])
        boundary=next((i for i in range(position+1,len(events))
                       if events[i]['kind']=='preflight'),len(events))
        receipts=[e for e in events[position+1:boundary] if e['kind']=='delivery' and
                  e.get('wire')==hashes[f'{n}.wire']]
        if len(receipts)!=1 or receipts[0].get('accepted_response') is not True:
            raise ValueError('source exchange acceptance not established')
    for req, res in ((wire,response),(after,accepted)):
        if res.get('error') or res.get('model') != req['model'] or len(res.get('choices',[]))!=1:
            raise ValueError('no confirmed model response')
    candidates = response['choices'][0]['message'].get('tool_calls') or []
    calls = [c for c in candidates if c['id']==call_id]
    history = [c for m in after['messages'] if m['role']=='assistant'
               for c in m.get('tool_calls') or [] if c['id']==call_id]
    replies = [m for m in after['messages'] if m['role']=='tool' and m['tool_call_id']==call_id]
    if len(calls)!=1 or history != calls or len(replies)!=1:
        raise ValueError('exact call and delivered feedback required')
    call = calls[0]
    value = dict(request=dict(tool=call['function']['name'],
                             arguments=json.loads(call['function']['arguments'])),
                 feedback=json.loads(replies[0]['content']),
                 tool_was_offered=call['function']['name'] in
                    {t['function']['name'] for t in wire.get('tools',[])},
                 scope='Original model-visible request and feedback only. Not independent physical truth, correct decision, reusable skill or learning label.')
    provenance = dict(run=root.name,turn=turn,call_id=call_id,model=wire['model'],
                      extraction='researcher copied original native exchange',
                      verification='source and next-request accepted delivery checked; content unverified',
                      source_hashes=hashes)
    return value, dict(body='Panda.sim',tool=call['function']['name']), provenance


def export(root, turn, call_id, output):
    from rua_r05.memory import Memory
    content, conditions, source = delivered(root, turn, call_id)
    json.dumps([content,conditions,source],allow_nan=False)
    output = Path(output)
    if output.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError('never write to original episode')
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x'):
        pass
    return Memory(output).record(content, conditions, source)


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run',type=Path);p.add_argument('--turn',type=int,required=True)
    p.add_argument('--call-id',required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    row=export(a.run,a.turn,a.call_id,a.out)
    print(json.dumps(dict(key=row['key'],output=str(a.out),
        authority=row['authority'],applicability='not established',learning_eligibility='not established')))

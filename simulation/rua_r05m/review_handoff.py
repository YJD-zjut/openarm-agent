"""Independent, offline D160/161 original-wire comparison. No service imports."""
import ast
import hashlib
import json
import os
import tarfile
from pathlib import Path

src = Path(os.environ['OPENARM_SIM_ROOT']) / 'R05M-sources'
original = src / 'I01-S029RAW1/raw/82a0586f941b40f5b920596fb03d7b9a'
d = src / 'I01-D160161'
sha = lambda b: hashlib.sha256(b).hexdigest()
hashes = {p.name: sha(p.read_bytes()) for p in d.iterdir()}
assert hashes['originals.tar.xz'] == '6ec8dd0d0cf0825ba4cb0071d7b222083edb18c93dece9feac8cf86787513941'
assert hashes['paged_evidence.py'] == '23d15ec0c68af3d660b6300468a7a0734fb1c553f9d29db68416a97c0f0e1e8a'
assert hashes['D161.json'] == '206338d1ddf75bc3b424f2e4197be30a206b6303d772e514765dcd59387b700a'
fn, = [n for n in ast.parse((d/'paged_evidence.py').read_text()).body
       if isinstance(n, ast.FunctionDef) and n.name == 'handoff']
ns = {'json': json}
exec(compile(ast.Module([fn], []), 'paged_evidence.py', 'exec'), ns)
mark = ns['handoff']
ledger, = original.glob('*.jsonl')
event, = [e for e in map(json.loads, ledger.read_text().splitlines()) if e['kind']=='research_followup']
task, eid = event['task'], event['id']
assert event['after_turn']==22
history, pairs = [], {}
for turn in range(1,57):
    raw = (original/f'{turn}.wire').read_bytes()
    w = json.loads(raw)
    ms = w['messages']
    if turn == 23:
        start = len(history)
        assert start == 59
    history.extend(ms if turn==1 else ms[max(i for i,m in enumerate(ms) if m['role']=='assistant'):])
    if turn not in (43,56):
        continue
    assert history[60]['content']==task and history[60]['role']=='user'
    text = ms[2]['content']
    refs = json.loads(text.split('record. ',1)[1])
    boundaries = [r['index'] for r in refs if 'historical_boundary_only' in r]
    for r in refs:
        m = history[r['index']]
        if 'calls' in r:
            assert m['role']=='assistant' and [x['function'] for x in m.get('tool_calls',[])] == r['calls']
        if 'execution' in r:
            assert json.loads(m['content'])['execution']==r['execution']
    changed = mark(w,history,start,task,eid)
    assert w==json.loads(raw) and mark(changed,history,start,task,eid)==changed
    expected = json.loads(raw)
    expected['messages'][2]['content'] += '\nActive goal received at original message index 60. Earlier records predate it.'
    assert changed==expected
    for args in [(history,start,task,eid+'x'),(history,start,task+'x',eid),
                 (history,start-1,task,eid),(history[:61],start,task,eid),
                 (history[:59]+[dict(history[59],tool_calls=[{}])]+history[60:],start,task,eid)]:
        assert mark(w,*args)==w
    expected['max_tokens'] -= 18
    pairs[turn] = dict(base=sha(raw), marked=expected, before=sum(i<60 for i in boundaries),
                       after=sum(i>60 for i in boundaries), refs=len(refs),
                       snapshot=json.loads(ms[-2]['content'])['snapshot_id'])
protocol = json.loads((d/'D161.json').read_bytes())
report = json.loads((d/'results.json').read_bytes())
assert [p['tag'] for p in protocol]==['t43-base','t43-mark','t56-mark','t56-base']
rows, ids, end = [], set(), 0
with tarfile.open(d/'originals.tar.xz') as t:
    names = [m.name for m in t if m.isfile()]
    assert sorted(names)==sorted('D161/'+p['tag']+'.'+ext for p in protocol for ext in ('wire','response','json'))
    for p,c in zip(protocol,report['cases'],strict=True):
        tag=p['tag']
        q=pairs[int(tag[1:3])]
        wire,resp,rec=[t.getmember('D161/'+tag+'.'+e) for e in ('wire','response','json')]
        assert end<=wire.mtime<=resp.mtime
        end=resp.mtime
        wb,rb,mb=[t.extractfile(m).read() for m in (wire,resp,rec)]
        w,r,m=map(json.loads,(wb,rb,mb))
        assert sha(wb)==p['sha'] and p.items()<=m.items()
        if tag.endswith('base'):
            assert sha(wb)==q['base']
        else:
            assert w==q['marked']
        assert (w['model'],w['temperature'],w['reasoning_effort'])==('qwen4',0,'low')
        assert r['id'] not in ids
        ids.add(r['id'])
        assert sha(rb)==m['response_sha']==c['response_sha']
        u=r['usage']
        a,b=u['prompt_tokens'],u['completion_tokens']
        assert a==p['prompt']==c['prompt'] and w['max_tokens']==p['limit']==32768-a-8
        assert b==c['generated'] and a+b==u['total_tokens']==m['total']
        choice,=r['choices']
        msg=choice['message']
        assert c['tag']==tag and choice['finish_reason']==c['finish']==m['finish']=='tool_calls'
        assert msg.get('content')==c['text']==m['text']==None and msg['tool_calls']==m['calls']
        calls=[x['function'] for x in m['calls']]
        assert [x['name'] for x in calls]==c['actions']
        assert set(c['actions'])<={'surface_point','hand_geometry'}
        points=[json.loads(x['arguments']) for x in calls if x['name']=='surface_point']
        assert len(points)==2 and all(x['snapshot_id']==q['snapshot'] for x in points)
        assert round(m['seconds'],3)==c['seconds']
        rows.append(dict(**c,wire=p['sha'],cached=u['prompt_tokens_details']['cached_tokens'],
                         points=points,elapsed=m['seconds'],response_id=r['id']))
assert sum(x['generated'] for x in rows)==report['generated']==1880
assert sum(x['generated']+x['prompt'] for x in rows)==report['tokens']==80132
assert round(sum(x['elapsed'] for x in rows),3)==report['request_seconds']==29.224
for q in pairs.values():
    del q['marked']
out=dict(hashes=hashes,history=pairs,rows=rows,negative_per_pair=5,
         scope='Original artifacts and pure handoff only; not retokenization, dispatch, causal benefit or whole-host audit')
(Path(os.environ['R04_OUTPUT'])/'audit.json').write_text(json.dumps(out,indent=2))
print(pairs)

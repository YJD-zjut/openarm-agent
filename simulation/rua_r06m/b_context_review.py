"""Read-only review of B04. Recover each window from its original public prefix."""
from hashlib import sha256
import json
import subprocess
import tarfile

from .contrast14 import SRC, OUT, load

pin = '71558f5c8d9e916388e02492f6b4e3b4a66da9e4'
comparison = subprocess.check_output(['git','show',pin+':simulation/rua_r06/results/R06B04/comparison.json'])
assert sha256(comparison).hexdigest() == '7700a2fc7de46f653c0d5626ca97e859672b5240a1a1accd12f39c29725651ad'
rows = json.loads(comparison)
assert [r['turn'] for r in rows] == list(range(21,67))
d = SRC/'R06D014'
manifest = {name:h for h,name in (line.split(None,1) for line in (d/'originals.sha256').read_text().splitlines())}
assert sha256((d/'subset.tar.xz').read_bytes()).hexdigest() == (d/'subset.sha256').read_text().split()[0]
pairs = {}
with tarfile.open(d/'subset.tar.xz') as tar:
    for entry in tar:
        data = tar.extractfile(entry).read()
        assert entry.name not in pairs and sha256(data).hexdigest() == manifest[entry.name]
        pairs[entry.name] = json.loads(data)
assert len(pairs) == len(manifest) == 6
src = load('R06S023')
ledger = src['log']
def read(n, suffix):
    return src['content'][src['run']+'/'+str(n)+'.'+suffix]

def amended(w, suffix, output):
    a,*tail = w['messages']
    return dict(w, max_tokens=output, messages=[dict(a,content=a['content']+suffix),*tail])

def compact(obj):
    return json.dumps(obj, separators=(',',':'),allow_nan=False)

results = []
through = 0
for row in rows:
    n = row['turn']
    k, = [i for i,r in enumerate(ledger) if r['kind']=='preflight' and r['turn']==n]
    wire = read(n,'wire')
    assert sha256(wire).hexdigest() == row['original'] == ledger[k]['wire']
    a = json.loads(wire)
    assert a['max_tokens'] == row['budget']
    prefix = ledger[:k]
    def events(kind):
        return [e for e in prefix if e['kind']==kind]
    initial = events('current_user_task')[0]
    task = (events('research_followup') or [initial])[-1]
    start = task['state_id'] if task is not initial else events('sample')[0]['state']['id']
    state = row['state']
    assert state['task']==dict(source=task['id'],start_state=start,instruction=task['task'])
    obs = [e for e in events('observation') if prefix.index(e)>prefix.index(task)]
    if obs:
        latest = max(enumerate(obs),key=lambda v:(v[1]['steps'],v[0]))[1]
        assert state['frame']==dict(source=latest['id'],step=latest['steps'],sensors=latest['cameras'])
    else:
        assert 'frame' not in state
    valid = [e for e in events('receipt') if e['result'].get('execution') and
             (e['result'].get('body') or {}).get('status')=='confirmed']
    left, right = valid[-2:]
    r = right['result']
    b, f = r['body'],r['physical_feedback']
    prev = left['result']['body']
    assert prev['steps']==f['start_step']
    diff = [round(x-y,7) for x,y in zip(b['eef'],prev['eef'],strict=True)]
    assert state['last_confirmed']==dict(source=right['id'],execution=r['execution'],
            action=f['request']['name'],status=r['status'],step=b['steps'],sim_s=b['time'],
            eef_m=b['eef'],gap_m=b['gap_m'],contact=b['contact_checks'],tcp_delta_m=diff)
    note = ''
    if events('isolated'):
        iso, = events('isolated')
        raw = iso['receipt']
        report = raw['unverified_backend_report']
        reason = report['evidence']['reported_first']
        assert report['execution_permission'] is False and raw['status']=='unknown'
        assert state['unresolved']==dict(source=iso['id'],execution=raw['execution'],
            request=raw['physical_feedback']['request'],status='unknown',current_body='unknown',
            verified_delta=None,execution_permission=False,unverified_first=reason)
        assert all(prefix.index(e)<prefix.index(iso) for e in events('dispatch'))
        note = ('\nHistorical execution boundary (unverified, no new measurement): '+
               compact(dict(execution=raw['execution'],status='unknown',unverified_first_report=reason,
                   dispatch_start_step=raw['physical_feedback']['start_step'],execution_permission=False))+
               ' Archive reads cannot confirm the outcome or resume motion. Reading the same stored step again returns the same capture.')
    else:
        assert 'unresolved' not in state
    total = sum(len(events(t)) for t in ('current_user_task','research_followup','observation','isolated','receipt'))
    total += sum(e['kind']=='sample' for e in prefix[:prefix.index(initial)])
    assert total==row['through'] and total-through==row['added']
    through = total
    result = dict(turn=n, start_state=start, source=right['id'], step=b['steps'],
                  unresolved=bool(note), sensors=state.get('frame',{}).get('sensors'),added=row['added'])
    if 'A' in row:
        assert row['A']['prompt']==json.loads(read(n,'response'))['usage']['prompt_tokens']
        x = amended(a,note,row['B']['output'])
        y = amended(x,'\nRecorded working state at request time. Prior observations are historical. '
              'TCP displacement is not object displacement. Unresolved execution invalidates '
              'the prior body as current. '+compact(state),row['C']['output'])
        for key,w in zip('ABC',(a,x,y)):
            serial = json.dumps(w).encode()
            q = row[key]
            assert sha256(serial).hexdigest()==q['sha']
            assert q['prompt']+q['output']==32768-8 and q['output']==w['max_tokens']
            assert q['fits']==(q['output']>=4096) and q['cause']==(b'release support lost' in serial)
        result.update(c_minus_b=row['C']['prompt']-row['B']['prompt'],c_room=y['max_tokens'])
        if n in (51,55,65):
            assert x==pairs[f'{n}.wire']
            assert row['B']['prompt']==pairs[f'{n}.response']['usage']['prompt_tokens']
            assert all(str(val) in str(x['messages']) for v in (left,right) for val in
                       [v['result']['execution'],*v['result']['body']['eef']])
            result.update(paired=True)
    results.append(result)
assert [r['turn'] for r in results if 'c_room' in r]==[22,23,28,29,48,49,51,55,65,66]
(OUT/'state.json').write_text(json.dumps(results,indent=2))
print(len(results),'prefixes',sum(r['unresolved'] for r in results),'isolated',
      [r['c_minus_b'] for r in results if 'c_room' in r], 'C counts provided, no tokenizer or model')

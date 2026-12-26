"""Reconcile incremental outcomes and the compacted S038 evidence, no policy."""
from .contrast14 import load, OUT
from hashlib import sha256
from base64 import b64decode
import json
import subprocess

ref='71558f5c8d9e916388e02492f6b4e3b4a66da9e4'
def report(n):
    tag=f'R06S{n:03}'
    previous=OUT.parent/('I01-R06BHAND1' if n<36 else 'I01-R06BHAND2')
    checks=json.loads((previous/(tag+'.json')).read_bytes())
    view=json.loads((previous/(tag+'-delivery.json')).read_bytes())
    c=load(tag)
    assert c['integrity']==checks['identity'] and c['run']==checks['run']
    def raw(name):return c['content'][c['run']+'/'+name]
    def published(name):return json.loads(subprocess.check_output(
        ['git','show',ref+':simulation/rua_r06/results/'+tag+'/'+name+'.json']))
    def events(k):return [r for r in c['log'] if r['kind']==k]
    cost=published('session_cost')
    prompt=generated=cached=0
    for e in events('preflight'):
        u=json.loads(raw(f"{e['turn']}.response"))['usage']
        prompt+=u['prompt_tokens']
        generated+=u['completion_tokens']
        cached+=u['prompt_tokens_details']['cached_tokens']
    life=(events('end')[0]['wall_ns']-next(e['wall_ns'] for e in c['log'] if 'wall_ns'in e))/1e9
    main=cost['main']
    assert cost['run']==c['run'] and abs(cost['first_timed_event_to_end_s']-life)<1e-6
    assert (main['requests'],main['total'],main['generated'],main['fresh'],main['cached'])==(
        len(events('preflight')),prompt+generated,generated,prompt-cached,cached)
    frames=[r for r in events('latest_window') if r['projected']]
    pre={e['turn']:e['wall_ns'] for e in events('preflight')}
    receipts={e['result'].get('execution'):e for e in events('receipt')}
    if n>=36:
        timing=published('timing')
        assert len(timing)==len(frames)
    for i,(frame,received) in enumerate(zip(frames,view['rows'],strict=True)):
        key=frame['execution']
        assert key==received['execution']
        assert receipts[key]['wall_ns']<=pre[received['turn']] and frame['returned_ns']<=pre[received['turn']]
        if n>=36:
            row=timing[i]
            assert (row['execution'],row['wire_turn'],row['step'],row['next_execution'])==(
                key,received['turn'],received['step'],received['next_dispatch'])
            assert row['latest_ready_before_last']==bool(received['remaining'])
            assert row['capture_ns']==frame['stages'][-1]['capture_ns']
            for k,v in [('ready_ms','capture_to_ready_ms'),('wire_ms','wire_ms'),('next_ctrl_ms','capture_to_next_control_ms')]:
                assert row[k]==received[v] or abs(row[k]-received[v])<.0011
    summary=dict(run=c['run'],turns=main['requests'],generated=generated,cached=cached,
                 fresh=prompt-cached,total=prompt+generated,wall_s=life,
                 delivered=len(frames),early=sum(bool(r['remaining']) for r in view['rows']),
                 first_batch=checks['note_attempts'][0],saves=len(checks['assets']))
    if n==37:
        summary['closures']=[dict(execution=k,eef=r['result']['body']['eef'],
              gap_m=r['result']['body']['gap_m'],contact=r['result']['body']['contact_checks'])
              for k,r in receipts.items() if k and k.split('/')[-1] in ('156','310','541')]
    if n==38:
        correct=json.loads(raw('14.response'))['choices'][0]['message']['content']
        details=[]
        for i in range(14,38):
            wire=json.loads(raw(f'{i}.wire'))
            ms=wire['messages']
            strings=[m['content'] for m in ms if isinstance(m['content'],str)]
            strings.extend(x['text'] for m in ms if isinstance(m['content'],list)
                           for x in m['content'] if x['type']=='text')
            images=[m for m in ms if isinstance(m['content'],list) and any(
                a['type']=='image_url' for a in m['content'])]
            last=next((a for a in images[-1]['content'] if a['type']=='image_url'),None) if images else None
            refs=next((s for s in strings if s.startswith('Historical references')),None)
            details.append(dict(turn=i,messages=len(ms),prior14=correct in strings,
                green_in_text=any('green' in x.lower() for x in strings),
                goal_present=any(json.dumps(events('current_user_task')[0]['task'])[1:-1] in x
                                 or events('current_user_task')[0]['task'] in x for x in strings),
                recall_available=any(t['function']['name']=='recall' for t in wire['tools']),
                recall_invoked='recall' in checks['turns'][i-1]['tools'],
                asset_reference_only=bool(refs and 'save_asset' in refs and 'not_started' in refs and not checks['assets']),
                last_first_image_sha256=sha256(b64decode(last['image_url']['url'].split(',')[1],validate=True)).hexdigest() if last else None))
        summary['context']=details
    return summary

for n in range(34,40):
    s=report(n)
    (OUT/f'{n}.json').write_text(json.dumps(s,ensure_ascii=False,indent=2))
    print(n,s['turns'],s['delivered'],s['early'],s['saves'],flush=True)

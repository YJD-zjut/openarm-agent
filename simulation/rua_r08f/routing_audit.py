"""Closed-run evaluator only. Reconcile operator, main and visual branch evidence.

Neither task success nor an in-flight correction follows from correct object
motion alone. Keep the actual traces and potential contradictory evidence.
"""
from hashlib import sha256
import json
import lzma
from pathlib import Path
import sys

from .routing import question,PROFILES,window
from .reader_timeline import evidence
from .episode_check import check
from .light_review import compare
from rua_r08m.effects import solve


def shadow(tag):
    base=Path('rua_r08f/OF'+tag)
    result=json.loads((base/'report.json').read_bytes())
    run=Path('runs')/result['run']
    hashes={k:h for h,k in [v.split('  ',1) for v in (base/'originals.sha256').read_text().splitlines()]}
    def raw(name):
        path=run/name
        blob=path.read_bytes()
        check(sha256(blob).hexdigest()==hashes[str(path)],name)
        return blob
    def load(name):return json.loads(raw(name))
    b=result['binding']
    case=PROFILES[b['fixture']]
    interval=window(b['fixture'])
    task=question(b['fixture'])
    check(result['job']=='R08OF'+tag and not result['followup'],'job')
    scenario=load('fixture_config.json')
    check(scenario['case']==case and scenario['interval_s']==list(interval) and
          scenario['geom']==('block0' if case=='unrelated' else 'block1'),'fixture')
    check(b['instruction_sha']==[sha256(task.encode()).hexdigest()],'goal')
    first=load('0.request.json')
    check([m['content'] for m in first['messages'] if m['role']=='user' and isinstance(m['content'],str)]==[task],'task binding')
    check('delivery-' not in str(first) and 'custody-' not in str(first) and 'later-' not in str(first) and 'latest-' not in str(first) and 'fixture_config' not in str(first),'hidden experimental field')
    hashes0=result['history'][0]
    check(hashes0['input_sha']==sha256(json.dumps(first,allow_nan=False).encode()).hexdigest(),'first request')
    raw('physics.npz')
    raw('solve.jsonl.gz')
    with lzma.open(base/'frames.json.xz') as f:frames=json.load(f)
    check(frames['run']==run.name and frames['trace_sha256']==sha256(raw('runtime.jsonl')).hexdigest(),'frames')
    if frames['scene_log']:
        check(frames['scene_log']==[json.loads(l) for l in raw('indicator.jsonl').splitlines()],'fixture clock')
    stream=evidence(tag)
    ops=result['operations']
    trace=[json.loads(v) for v in raw('runtime.jsonl').splitlines()]
    owner={e['cid']:e for e in trace if e.get('stage')=='committed'}
    proposals=[]
    for item in result['history']:
        if item['role']!='actor':continue
        turn=item['turn']
        response=load(f'{turn}.response.json')
        if item['terminal']=='context_limit':
            check(response['error']=='context_limit' and not item.get('submit_ns'),'local context stop')
            proposals.append(dict(turn=turn,not_sent=item['terminal'],expected=item['expected'],calls=[]))
            continue
        m=response['choices'][0]['message']
        c=[]
        for candidate in m.get('tool_calls') or []:
            f=candidate['function']
            try:args=json.loads(f['arguments'])
            except (ValueError,TypeError):args={}
            cid=candidate['id']
            entry=dict(tool=f['name'],owner_commit_ns=owner[cid]['host_ns'] if cid in owner else None)
            if isinstance(args,dict):
                for k in ('x_m','y_m','holding_state','frame','translation_m'):
                    if k in args:entry[k]=args[k]
            c.append(entry)
        proposals.append(dict(turn=turn,submitted_ns=item['submit_ns'],reply_ns=item['reply_ns'],
                    statement=m.get('content'),calls=c))
    active=[]
    for op,f in zip(ops,frames['intervals'],strict=True):
        check(op['attempt']==f['attempt'] and op['cid']==f['cid'],'foreign interval')
        i=op.get('next_actor')
        if i is None:continue
        q=load(f'{i}.request.json')
        message=next(m for m in q['messages'] if m.get('tool_call_id')==op['cid'])
        item=json.loads(message['content'])
        for s in f['samples']:
            if not (interval[0]<s['sim_s']<=interval[1]):continue
            h=s['chest_sha256']
            raw_image=h in result['history'][i]['image_sha']
            seq=any(e[1]==s['source'] for e in (item.get('sequence') or {}).get('samples',[]))
            timing={}
            if b['fixture'].startswith('later-') or b['feedback'] in ('live','serial') or b['history'] in ('glance','watch','surface','cue','watch_cue'):
                sid=s['source']
                frame,=[e for e in trace if e.get('public',{}).get('evidence_id')==sid]
                t=frame['published_ns']
                reader=[r for r in trace if r.get('event')=='draft_reply' and r['cid']==op['cid']]
                ready=(reader[0]['reply_ns']-t)*1e-6 if reader else None
                check(frame['call_id']==op['cid'] and frame['views']['d415']['png_sha256']==h,'frame origin')
                published=[r['turn'] for r in result['history'] if r['role']=='actor' and
                           h in r.get('image_sha',[]) and r['submit_ns']>=t]
                attached=[e['turn'] for e in trace if e['event']=='historical_highlights' and
                          sid in e['evidence']]
                check(all(j in published for j in attached),'undelivered history')
                recall=[(a['i'],a['id']) for a in load('events.json')['calls'] if
                        a['tool']=='review_feedback' and (a.get('result') or {}).get('evidence_id')==sid]
                timing=dict(published_ns=t,proposal_ready_relative_ms=ready,
                            visible_on=published,recalled=recall,attached=attached)
            active.append(dict(**timing,turn=i,phase=s['phase'],source=s['source'],shot_s=s['sim_s'],
                     image=h,raw_image=raw_image,sequence=seq,
                     visible_record=bool(raw_image or seq),request_ns=result['history'][i]['submit_ns']))
    groups=solve(run)
    first_period=next((e for e in result['physical']['periods'] if e['period']=='first'),None)
    target=first_period and first_period['objects']['block0']
    other=first_period and first_period['objects']['block1']
    first_carry=next((s for s in groups['block0'] if s['pad_pairs']>=2 and not s['table'] and not s['n_other']),None)
    return dict(tag=tag,run=run.name,fixture=case,start=hashes0['input_sha'],
        first_wire=hashes0['sha256'],commit=result['code'],feedback=b['feedback'],delay=b['defer_visual'],
        termination=result['termination'],isolated=result['controller_isolated'],clock=stream,
        event_captures=active,proposals=proposals,refusals=result['refusals'],
        yellow=target,other=other,first_two_pad_without_support=first_carry['t'] if first_carry else None,
        note='Optical event timing and actual pixel differences are separate. Physical motion and semantic explanation require separate review.')


def audit(tags):
    check(__debug__ and tags,'normal interpreter and inputs required')
    out=[shadow(t) for t in tags]
    # Use the original early-frame comparison only on normalized, offline copies.
    comparison=compare(tags,delivery=True)
    for a,b in zip(out,comparison,strict=True):
        check(a['run']==b['run'] and a['fixture']==b['condition'],'fixture audit')
        if a['tag']==b.get('compared_to'):
            a['clock_match']=dict(paired=False,reason='no earlier motion control')
            continue
        a['clock_match']={k:b[k] for k in ('compared_to','same_prefix_samples','same_prefix_until_s',
            'objects_contact_steps') if k in b}
        a['clock_match']['same_time_delta']=[{k:v for k,v in f.items() if k!='rgb'}
                  for f in b['motion'][0]['frames'] if 'changed_pixels' in f] if b['motion'] else []
    return out


if __name__=='__main__':
    print(json.dumps(audit(sys.argv[1:]),ensure_ascii=False,allow_nan=False,indent=1))

"""After exit only. No cue or privileged states shared with runtime."""
import json,sys
from hashlib import sha256
from pathlib import Path
from rua_r05.placement_windows import verify_boxes,partition,placement
from rua_r05.exchanges import audit
from rua_r06.reconcile import lines,check
from rua_r06.watch import render


def score(root):
    ledger=lines(next(root.glob('?'*32+'.jsonl')))
    check(ledger[-1]['kind']=='end','incomplete')
    chain=audit(root,'Panda')
    goal,=[e for e in ledger if e['kind']=='current_user_task']
    tags=[e['tag'] for e in ledger if e['kind']=='r05_config']
    drafts={f'R06S{i:03}' for i in (*range(14,20),27,28,29,30,32,33)}
    draft=any(t in drafts for t in tags)
    if draft:check(len(tags)==1,'ambiguous draft identity')
    task='draft_task.txt' if draft else 'signal_task.txt'
    if tags in (['R06S025'],['R06S026'],['R06S034'],['R06S035'],['R06S036'],['R06S037'],['R06S038'],['R06S039']):
        task='air_task.txt'
    check(goal['task']==Path(__file__).with_name(task).read_text().strip(),'goal')
    verify_boxes(root/'actual.xml','R05W')
    physical=lines(root/'evaluation/a11.jsonl')
    rows,_=partition(physical,ledger,[])
    profile=json.loads((root/'re_window.json').read_bytes())['signal']
    early={'R06S032':('cue','frame-live'),'R06S033':('cue','frame-serial'),
           'R06S027':('cue','early-live'),'R06S028':('cue','early-serial'),
           'R06S030':('cue','early-pull'),'R06S029':('other','early-live')}
    if len(tags)==1 and tags[0] in early:
        check(profile==early[tags[0]][0],'early profile')
    elif task=='air_task.txt':
        check(profile=={'R06S025':'aircue','R06S026':'airother','R06S034':'aircue','R06S035':'aircue','R06S036':'steady','R06S037':'steady','R06S038':'airother','R06S039':'airother'}[tags[0]],'airborne profile')
    else:
        check(profile in ('cue','late','other'),'profile')
    clock=lines(root/'clock.jsonl')
    changes=[c for c in clock if c['kind']=='renderer_change_after_sample']
    check(len(changes)<=1,'multiple events')
    out=dict(profile=profile,change=changes,task=goal,terminal=ledger[-1],
             physical=placement(rows,19),requests=chain['requests'],main_tokens=chain['root_tokens'],
             unresolved=chain['not_bound_to_next_wire'],learning_eligibility=None)
    sequence=[]
    for e in ledger:
        if e['kind']!='dispatch':continue
        key=e['execution']
        samples=[r for r in rows if r['key'][0]==key]
        pacing,=[c for c in clock if c.get('execution')==key and c['kind']=='pacing_boundary']
        ctrl=next(c for c in clock if c['kind']=='input' and c['step']==pacing['step']+1)
        sequence.append(dict(key=key,dispatch_ns=e['wall_ns'],first_input_ns=ctrl['ns'],
                             start_step=pacing['step'],command=e['cmd'],first_xyz=samples[0]['objects']['19']['xyz'],
                             final_xyz=samples[-1]['objects']['19']['xyz'],terminal_s=samples[-1]['time']))
    out['sequence']=sequence
    results=[e for e in ledger if e['kind']=='watch_result']
    pull=tags==['R06S030']
    if pull and any(e['kind']=='watch_start' for e in ledger):
        ref,=[e for e in ledger if e['kind']=='watch_reference']
        results.append(json.loads((root/'r06-opinion/background.json').read_bytes()))
        check(ref['call_id']==results[0]['call_id'] and ref['task']==goal['id'],'background task')
        out.update(reference=ref,reference_turns=[],readbacks=[])
    if not results:return dict(out,opinion=None)
    opinion,=results
    start,=[e for e in ledger if e['kind']=='watch_start']
    finish,=[e for e in ledger if e['kind']=='watch_return']
    check(start['call_id']==finish['call_id']==opinion['call_id'] and start['task']==goal['id']==opinion['task'],'identity')
    out.update(opinion=opinion,mode=start['mode'],return_ns=finish['returned_ns'])
    if opinion['status']=='frame':
        from rua_r06.watch import caption,review_step
        mode=start['mode']
        check(early[tags[0]]==(profile,mode),'frame mode')
        check(opinion['step']==review_step(start['start_step'],mode),'sample step')
        picture=render(root,opinion)
        picture['content'][0]['text']=caption(opinion)+picture['content'][0]['text']
        check(start['started_ns']<=opinion['capture_ns']<=finish['returned_ns'],'frame scope')
        check(opinion['capture_ns']<=opinion['received_ns']<=opinion['ready_ns']<=opinion['wall_ns'],'frame time')
        if mode=='frame-serial':check(finish['returned_ns']<=opinion['received_ns'],'serial')
        turns=[]
        for e in ledger:
            if e['kind']!='preflight':continue
            w=(root/f"{e['turn']}.wire").read_bytes()
            check(sha256(w).hexdigest()==e['wire'],'main hash')
            if picture in json.loads(w)['messages']:
                check(e['wall_ns']>=opinion['wall_ns'] and opinion['projected'],'premature image')
                turns.append(e['turn'])
        out.update(frame_turns=turns,ready_vs_return_ms=(opinion['ready_ns']-finish['returned_ns'])/1e6)
        return out
    if opinion['status']!='advice':return out
    folder=root/'r06-opinion'
    info=json.loads((folder/'candidate-1.json').read_bytes())
    packet=info['source']
    base=start['start_step']
    expected=(base//5+2)*5
    if len(tags)==1 and tags[0] in early:
        check(start['mode']==early[tags[0]][1],'early mode')
        expected=next(n for n in range(base+2,base+7) if n%5==0)
    check(packet['run']==root.name and packet['evidence']==opinion['evidence'] and
          packet['step']==opinion['step']==expected,'source')
    wire=(folder/'1.wire').read_bytes()
    raw=(folder/'1.response').read_bytes()
    check(sha256(wire).hexdigest()==info['wire'] and sha256(raw).hexdigest()==info['response_sha'],'opinion hashes')
    check(json.loads(wire)['messages'][-1]==render(root,packet),'actual observation')
    check(json.loads(raw)['choices'][0]['message']['content']==opinion['text'],'opinion source')
    check(start['started_ns']<=packet['capture_ns']<=info['send_ns']<=info['response_ns']<=info['ready_ns'],'clock')
    out['review_tokens']=info['spent']
    out['offsets_from_return_ms']={k:(info[k]-finish['returned_ns'])/1e6 for k in ('send_ns','response_ns','ready_ns')}
    deliveries=[]
    for e in ledger:
        if e['kind']!='preflight' or e['wall_ns']<finish['returned_ns']:continue
        w=(root/f"{e['turn']}.wire").read_bytes()
        check(sha256(w).hexdigest()==e['wire'],'main hash')
        for m in json.loads(w)['messages']:
            s=m.get('content')
            if pull and isinstance(s,str) and ref['reference'] in s:
                if m['role']=='user' and s.startswith('Optional read_review reference'):
                    out['reference_turns'].append(e['turn'])
                if m['role']=='tool':
                    view=json.loads(s)
                    if view.get('reference')==ref['reference']:
                        check(view['review']==opinion or view['review']=={'status':'pending'},'review result')
                        out['readbacks'].append([e['turn'],view['review']['status']])
                        if view['review']==opinion:
                            check(e['wall_ns']>=info['ready_ns'],'review not ready')
                            deliveries.append(dict(turn=e['turn'],preflight_ns=e['wall_ns']))
            if not isinstance(s,str) or not s.startswith('Automatic read-only model opinion'):continue
            body=json.loads(s.partition('Decide independently. ')[2])
            check(body==dict(task=goal['id'],source_call=opinion['call_id'],sample=packet['step'],
                       evidence=packet['evidence'],historical_opinion=opinion['text']),'opinion delivery')
            deliveries.append(dict(turn=e['turn'],preflight_ns=e['wall_ns']))
    out['opinion_in_wire']=deliveries
    out['subsequent_controls']=[s['key'] for s in sequence if s['dispatch_ns']>finish['returned_ns']]
    return out


if __name__=='__main__':print(json.dumps(score(Path(sys.argv[1])),indent=2,allow_nan=False))

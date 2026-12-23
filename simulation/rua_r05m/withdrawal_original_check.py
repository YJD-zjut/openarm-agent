"""Independent paired original wire/response checks; no model or simulator invocation."""
import copy,hashlib,json,os,tarfile
from pathlib import Path

def main(sources,original):
    sources=Path(sources);original=Path(original)/'raw/ad765c62a0fd4546a9d7c5dd907bcc94';results=[]
    for group,nums in [('D117-122',range(117,123)),('D123-126',range(123,127))]:
        path=sources/(group+'.tar.xz');items=[]
        with tarfile.open(path) as t:
            members=[m for m in t if m.isfile()];names=[m.name for m in members];assert len(names)==len(set(names))
            assert len(names)==len(nums)*3
            for n in nums:
                tag=f'R05D{n}';meta=json.load(t.extractfile(f'{group}/{tag}.json'));wb=t.extractfile(f'{group}/{tag}.wire').read();rb=t.extractfile(f'{group}/{tag}.response').read();w=json.loads(wb);r=json.loads(rb)
                assert hashlib.sha256(wb).hexdigest()==meta['sha'] and hashlib.sha256(rb).hexdigest()==meta['response_sha']
                parent=json.loads((original/f"{meta['turn']}.wire").read_text());expected=copy.deepcopy(parent)
                assert w['model']==parent['model']=='qwen4' and w['reasoning_effort']==parent['reasoning_effort']=='low'
                response=r['choices'][0];assert r['usage']['total_tokens']==meta['total'] and response['message'].get('tool_calls',[])==meta['calls'] and response['finish_reason']==meta['finish']!='length'
                expected['max_tokens']=w['max_tokens'];extra={}
                if n<123:
                    text=parent['messages'][2]['content'];heading,sep,tail=text.partition('record. ');assert sep
                    refs,k=json.JSONDecoder().raw_decode(tail);mode=meta['mode'];recent=[x for x in refs if x['index']>=77];outcomes=[x for x in recent if 'execution' in x];assert len(outcomes)==9
                    selected=recent if mode=='c' else [x for x in refs if x not in outcomes]+outcomes if mode=='r' else refs
                    expected['messages'][2]['content']=heading+sep+json.dumps(selected,separators=(',',':'))+tail[k:]
                    extra=dict(history_mode=mode,original_max_tokens=parent['max_tokens'],registered_max_tokens=w['max_tokens'])
                else:
                    i=next(i for i,m in enumerate(parent['messages']) if isinstance(m.get('content'),list));pc=parent['messages'][i]['content'];wc=w['messages'][i]['content'];assert wc[:-2]==pc
                    label='Current capture repeated (agentview).' if meta['mode']=='repeat' else 'Historical capture at start of active goal (agentview).'
                    assert wc[-2]==dict(type='text',text=label) and wc[-1]['type']=='image_url'
                    if meta['mode']=='repeat':assert wc[-1]==pc[2]
                    else:assert wc[-1]!=pc[2]
                    expected['messages'][i]['content']=wc
                    assert w['max_tokens']==4096
                    extra=dict(image_mode=meta['mode'],current_image_sha256=hashlib.sha256(pc[2]['image_url']['url'].encode()).hexdigest(),added_image_sha256=hashlib.sha256(wc[-1]['image_url']['url'].encode()).hexdigest(),historical_parent30_wire_supplied=(original/'30.wire').exists(),labels_differ_between_arms=True)
                assert w==expected
                tool=response['message']['tool_calls'][0]['function'];args=json.loads(tool['arguments'])
                assert tool['name']==('preview_move' if meta['turn']==64 else 'execute_plan')
                if meta['turn']==65:assert args=={'ref':'p15'}
                items.append(dict(tag=tag,parent_turn=meta['turn'],wire_sha256=meta['sha'],response_sha256=meta['response_sha'],usage=r['usage'],finish=response['finish_reason'],tool=tool['name'],args=args,**extra))
        total=sum(x['usage']['total_tokens'] for x in items);assert total==(152046 if group=='D117-122' else 109938)
        results.append(dict(group=group,archive_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),archive_bytes=path.stat().st_size,requests=items,total_tokens=total))
    pairs=results[1]['requests'];assert pairs[1]['added_image_sha256']==pairs[2]['added_image_sha256']
    out=dict(contributor='Monitor',peer_fixed='2aea81fa8eadd970b2b015bbcb7bb514d8a68d7f',groups=results,model_calls=0,physical_integrations=0,scope='Ten fixed raw requests/responses, original source64/65 controls, history content-only transformations and exact unchanged remainder, repeated-image byte identity and response category/cost verified. Added historical image cannot be traced to original30.wire from this subset, since that source is not supplied. Labels change with image provenance, so not pixel-only causal control; no executed follow-up, no stable causal or task-performance claim.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('ten original history/image probes reconciled; missing original30 source and label confound retained')

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])

"""Independent eight frozen terminal/pre-dispatch evidence replay checks."""
import base64,copy,hashlib,io,json,os,tarfile
from pathlib import Path
from PIL import Image

def main(sources,original):
    sources=Path(sources);p=Path(original)/'raw/ad765c62a0fd4546a9d7c5dd907bcc94';parents={n:json.loads((p/f'{n}.wire').read_text()) for n in (65,91,100)}
    hist=parents[65]['messages'][2]['content'].partition('record. ')[2];refs,_=json.JSONDecoder().raw_decode(hist);records=[r for r in refs if 'execution' in r and r['index']>=77];assert len(records)==9
    ledger=[json.loads(x) for x in next(p.glob('[0-9a-f]'*32+'.jsonl')).read_text().splitlines()];follow=next(i for i,x in enumerate(ledger) if x['kind']=='research_followup');collected={};groups=[]
    def pixels(w):
        out=[]
        for m in w['messages']:
            if not isinstance(m.get('content'),list):continue
            for item in m['content']:
                if item['type']!='image_url':continue
                raw=base64.b64decode(item['image_url']['url'].split(',',1)[1],validate=True)
                with Image.open(io.BytesIO(raw)) as image:assert image.size==(384,384);image.verify()
                out.append(hashlib.sha256(raw).hexdigest())
        return out
    for group,nums in [('D127-130',range(127,131)),('D131-134',range(131,135))]:
        path=sources/(group+'.tar.xz');items=[]
        with tarfile.open(path) as t:
            ms=[m for m in t if m.isfile()];assert len(ms)==len(nums)*3 and len({m.name for m in ms})==len(ms)
            for n in nums:
                key=f'R05D{n}';meta=json.load(t.extractfile(f'{group}/{key}.json'));wb=t.extractfile(f'{group}/{key}.wire').read();rb=t.extractfile(f'{group}/{key}.response').read();w=json.loads(wb);r=json.loads(rb);collected[n]=(w,r)
                assert hashlib.sha256(wb).hexdigest()==meta['sha'] and hashlib.sha256(rb).hexdigest()==meta['response_sha']
                assert r['usage']['total_tokens']==meta['total'] and r['choices'][0]['finish_reason']==meta['finish']!='length'
                assert r['choices'][0]['message'].get('tool_calls')==meta['calls']
                extra={};mode=meta['mode']
                if n<131:
                    expected=copy.deepcopy(parents[100]);field=expected['messages'][2];assert field['content'].startswith('Historical directory only.')
                    if mode in ('records','both'):field['content']+='\nHistorical execution records (not current): '+json.dumps(records,separators=(',',':'))
                    if mode in ('images','both'):
                        content=w['messages'][2]['content'];assert len(content)==5 and content[0]==dict(type='text',text=field['content'])
                        assert all(content[i]['type']=='text' and content[i]['text'].startswith('Historical agentview, snapshot ') for i in (1,3))
                        assert all(content[i]['type']=='image_url' for i in (2,4));field['content']=content
                    expected['max_tokens']=8192;assert w==expected
                    assert {q['function']['name'] for q in w['tools']}=={'past_view','last_receipt'}
                    if n==129:
                        calls=r['choices'][0]['message']['tool_calls'];assert [json.loads(c['function']['arguments'])['index'] for c in calls]==[157,164,173]
                    if n in (127,128,130):assert not r['choices'][0]['message'].get('tool_calls')
                    extra=dict(original100_other_fields_unchanged=True,original30_and63_wires_supplied=(p/'30.wire').exists() and (p/'63.wire').exists(),delivered_pngs=pixels(w))
                else:
                    turn=meta['turn'];assert turn in (81,91);parent=parents.get(turn)
                    if parent is not None:
                        expected=copy.deepcopy(parent);expected['max_tokens']=w['max_tokens'];expected['messages'][2]=w['messages'][2];assert w==expected
                    if mode=='boundaries':
                        text=w['messages'][2]['content'];marker='Historical execution boundaries for this goal only. TCP/contact samples, not object identity, current state or task verdict. ';assert marker in text
                        bs,_=json.JSONDecoder().raw_decode(text.split(marker,1)[1]);assert len(bs)==(10 if turn==81 else 11)
                        cutoff=next(i for i,x in enumerate(ledger) if x['kind']=='preflight' and x['turn']==turn)
                        keys=[x['execution'] for x in ledger[follow:cutoff] if x['kind']=='dispatch'];assert [x['execution'] for x in bs]==keys
                        for boundary in bs:
                            result=next(x['result'] for x in ledger[follow:cutoff] if x['kind']=='receipt' and x.get('result',{}).get('execution')==boundary['execution']);b=boundary['historical_boundary_only'];body=result['body']
                            assert boundary['status']==result['status'] and b['step']==body['steps'] and b['sim_s']==body['time'] and b['eef_world_m']==body['eef'] and b['gap_m']==body['gap_m'] and b['contact_checks']==body['contact_checks']
                            assert set(boundary)=={'execution','status','historical_boundary_only'} and set(b)<={'stop','action','step','sim_s','eef_world_m','gap_m','contact_checks','command'}
                        extra['boundary_fields_match_original_prior_receipts']=True
                    extra=dict(original_parent_supplied=parent is not None,delivered_pngs=pixels(w))
                calls=r['choices'][0]['message'].get('tool_calls') or []
                items.append(dict(tag=key,mode=mode,parent_turn=meta.get('turn',100),wire_sha256=meta['sha'],response_sha256=meta['response_sha'],usage=r['usage'],max_tokens=w['max_tokens'],calls=[dict(name=c['function']['name'],args=json.loads(c['function']['arguments'])) for c in calls],text=r['choices'][0]['message'].get('content'),**extra))
        assert sum(x['usage']['total_tokens'] for x in items)==(36849 if group=='D127-130' else 54603)
        groups.append(dict(group=group,archive_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),requests=items,total_tokens=sum(x['usage']['total_tokens'] for x in items)))
    for left,right in [(131,132),(133,134)]:
        a,b=map(lambda n:collected[n][0],(left,right));assert a['max_tokens']==b['max_tokens'];a=copy.deepcopy(a);a['messages'][2]=b['messages'][2];assert a==b
    for n in (131,132):
        calls=collected[n][1]['choices'][0]['message']['tool_calls'];assert len(calls)==1 and calls[0]['function']['name']=='execute_plan' and json.loads(calls[0]['function']['arguments'])==dict(ref='p17')
    for n in (133,134):assert {x['function']['name'] for x in collected[n][1]['choices'][0]['message']['tool_calls']}=={'surface_point'}
    assert collected[128][0]['messages'][2]['content'][1:]==collected[130][0]['messages'][2]['content'][1:]
    assert len(pixels(parents[100]))==6 and len(set(pixels(parents[100])))==4
    out=dict(contributor='Monitor',peer_fixed_terminal='292c5bab6c20d98c500333faf11b2f5b1cc2348a',peer_fixed_predispatch='81400385c526272a1ea627f5e1798fca05e513a2',groups=groups,original100_delivered_image_entries=6,original100_distinct_pngs=4,original30_63_81_wires_missing=[n for n in (30,63,81) if not (p/f'{n}.wire').exists()],model_calls=0,physical_integrations=0,scope='Original raw inputs/response hashes, bounded content changes, nine exact historical records, decoded delivered image presence and controlled pair differences independently checked. No model attention certification, actual tool execution, stable causal effect or autonomous recovery. Missing source30/63/81 limits added image provenance and before81 parent-boundary verification; do not label these unavailable sources failed or new behavior successful.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('eight original terminal/pre-dispatch replays reconciled; provenance limits retained')

if __name__=='__main__':
    import sys
    main(*sys.argv[1:])

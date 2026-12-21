"""Q13: read-only join. Privileged records never enter the policy."""
import hashlib,json,re,sys,math
from pathlib import Path
from r03f_evidence import events,root
from rua_r04a.panda_files import archive

def service(raw):
    rows=[]
    for line in raw.decode().splitlines():
        if line.startswith('[server] thinking budget 3056 tokens, output cap 4096 (answer-room auto)'):
            rows.append([line])
        elif line.startswith('[server] thinking budget reached') or line.startswith('[server] s1 done'):
            rows[-1].append(line)
    assert len(rows)==272
    return rows[-109:]

def physics(data):
    records=data('a11.jsonl')
    boundaries={b['receipt']['execution']:b for b in data('boundary.jsonl')}
    ends={}
    prev=tracked=None
    for x in records:
        assert not x['error']
        hits=x['fingers']
        assert all(ok for _,_,ok in hits)
        bodies={b for _,b,_ in hits}
        if bodies:
            if tracked is None:
                assert x['action']=='close'
                tracked=next(iter(bodies))
            assert bodies=={tracked}
        o=x['objects'].get(str(tracked))
        both={a for a,_,_ in hits}&{14,15} and {a for a,_,_ in hits}&{16,17}
        paired=bool(both and prev is not None and math.dist(prev,o['rel'])<=.008)
        prev=o['rel'] if both else None
        if x['terminal'] and x['action']=='release' and not hits:tracked=None
        fact=dict(empty=tracked is None,supported=tracked is not None and 1 in o['links'],opposed_recent=paired)
        assert fact==x['facts'],(x['time'],fact,x['facts'])
        if not x['terminal']:continue
        key=x['key'][0]
        b=boundaries[key]
        z=b['end46']
        assert z['contact_facts']==fact and z['time']==x['time'] and z['empty']==fact['empty']
        ends[key]=dict(step=b['end'],sim_s=z['time'],gap_m=max(z['jaw'])-min(z['jaw']),
            contact_checks=fact,action=x['action'],eef=z['eef'],diagnostic_body=tracked,
            diagnostic_clearance_m=o['clearance'] if o else None)
    assert len(ends)==len(boundaries)
    return ends,len(records)

def check(b,row):
    assert row['gap_m']==b['gap_m'] and row['contact_checks']==b['contact_checks']
    assert b['sim_s']==row.get('time',row.get('sim_s'))
    assert b['eef']==row.get('eef',row.get('eef_world_m'))

def review(tag,logs=None):
    path=root/tag
    files,n,wire,data=archive(path)
    ends,num=physics(data)
    result=dict(samples=num,boundaries=ends,turns=[])
    if not n:return result
    ev=events(tag)
    by=lambda k:[e for e in ev if e['kind']==k]
    sample={e['snapshot_id']:e['state'] for e in by('sample')}
    metrics=[e['result'] for e in by('metric') if e['result']['status']!='not_started']
    refused=[e for e in by('metric') if e['result']['status']=='not_started']
    if refused:
        assert all('world_m' not in e['result'] and e['result']['reason'] for e in refused)
        result['refused_metrics']=refused
    steps={b['step']:b for b in ends.values()}
    for x in sample.values():check(steps[x['steps']],x)
    for m in metrics:
        x=sample[m['query']['snapshot_id']]
        assert x['id']==m['state_id'] and x['time']==m['measured_sim_s']
    result.update(metrics=metrics,host=by('host_limits')[0],config=by('free_transfer_config')[0])
    assert len(by('preflight'))==len(by('delivery'))==len(by('capacity_choice'))==n
    for i in range(n):
        w=wire(i+1)
        pre,delivery,cap=[by(k)[i] for k in ('preflight','delivery','capacity_choice')]
        assert files[f'{i+1}.wire']==pre['wire']==delivery['wire'] and delivery['accepted_response']
        r=json.loads((path/f'{i+1}.response').read_bytes())
        u=r['usage']
        pp,tg=u['prompt_tokens'],u['completion_tokens']
        assert pp==pre['expected']==cap['selected'] and tg<=w['max_tokens']<=32768-pp
        assert w['messages'][1]['content']==result['config']['task']
        shown=[];hist=[];direct=[];measures=[];views=[]
        for m in w['messages']:
            s=m.get('content')
            if isinstance(s,list):
                t=s[0].get('text','')
                if t.startswith('{"snapshot":'):
                    a=json.loads(t)
                    sid=a['snapshot']['snapshot_id']
                    b=a['body']
                    assert sample[sid]==b
                    check(steps[b['steps']],b)
                    shown.append([sid,b['steps']])
                else:views.append(t[:80])
            if m['role']=='tool':
                v=json.loads(s)
                if v.get('execution') in ends:
                    check(ends[v['execution']],v['body'])
                    direct.append(v['body']['steps'])
                if v.get('query') and 'world_m' in v:measures.append(v['measured_sim_s'])
            if isinstance(s,str) and s.startswith('Historical references '):
                refs=json.JSONDecoder().raw_decode(s.partition('record. ')[2])[0]
                for ref in refs:
                    if 'historical_boundary_only' in ref:
                        v=ref['historical_boundary_only']
                        check(ends[ref['execution']],v)
                        hist.append(v['step'])
                    if 'measured_surface_only_not_center' in ref:
                        fact=ref['measured_surface_only_not_center']
                        assert any(all(m[k]==fact[k] for k in ('state_id','measured_sim_s','query','world_m')) for m in metrics)
                        measures.append(fact['measured_sim_s'])
        cached=u['prompt_tokens_details']['cached_tokens']
        if logs:
            match=re.search(r'pp=(\d+)/(\d+)c .*?tg=(\d+) ',logs[i][-1])
            assert match and tuple(map(int,match.groups()))==(pp,cached,tg),(i,pp,cached,tg,logs[i][-1])
        result['turns'].append(dict(turn=i+1,raw=cap['full'],sent=pp,cached=cached,projected=cap['compressed'],
            images=pre['images'],shown=shown,other_views=views,history_steps=hist,receipt_steps=direct,
            surface_times=measures,max_tokens=w['max_tokens'],completion=tg,
            reasoning=u['completion_tokens_details']['reasoning_tokens'],server_wrap=len(logs[i])==3 if logs else None,
            finish=r['choices'][0]['finish_reason'],elapsed_s=(delivery['wall_ns']-pre['wall_ns'])/1e9,
            recall=any(t['function']['name']=='recall' for t in w['tools'])))
    return result

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    if len(sys.argv)>1:
        raw=Path(sys.argv[1]).read_bytes()
        logs=service(raw)
        print(json.dumps(dict(sha256=hashlib.sha256(raw).hexdigest(),tail=logs)))
    else:
        logs=json.loads(Path('r04b_checks/service.json').read_bytes())['tail']
        for tag,part in [('R04S151',logs[:58]),('R04S152',logs[58:]),('R04S145',None)]:
            result=review(tag,part)
            Path('r04b_checks',tag+'.json').write_text(json.dumps(result,ensure_ascii=False,indent=1))
            turns=result['turns']
            print(tag,result['samples'],len(turns),sum(t['server_wrap'] for t in turns),sum(t['projected'] for t in turns))

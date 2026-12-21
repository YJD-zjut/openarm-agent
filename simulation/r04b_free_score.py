"""Join the local service counters and post-answer physical evidence. No execution."""
import sys,re,json
from pathlib import Path
from r04b_free import register,CASES
from r04a_signal_audit import inspect
from r04a_wire_pixels import check
from r03f_evidence import root
from r04b_window import room
from r04b_trace import review

def counters(path):
    rows=[]
    for line in Path(path).read_text().splitlines():
        if line.startswith('[server] thinking budget ') and 'output cap' in line:
            active=[line]
        elif line.startswith('[server] thinking budget reached'):active.append(line)
        elif line.startswith('[server] s1 done'):
            rows.append(active+[line])
            active=None
    return rows

def score(tag,group):
    register(tag)
    exp=inspect(tag)
    times=exp['resources']
    assert times['requests']==len(group)==times['wires']
    pixels=check(tag)['frames']
    calls=[]
    for n,g in enumerate(group,1):
        u=json.loads((root/tag/f'{n}.response').read_bytes())['usage']
        pp=u['prompt_tokens']
        wire=json.loads((root/tag/f'{n}.wire.refs').read_bytes())
        match=re.search(r'pp=(\d+)/(\d+)c .*?tg=(\d+) ',g[-1])
        assert tuple(map(int,match.groups()))==(pp,u['prompt_tokens_details']['cached_tokens'],u['completion_tokens'])
        assert room(pp)==wire['max_tokens']==int(re.search(r'output cap (\d+)',g[0])[1])
        calls.append(dict(turn=n,prompt=pp,output=u['completion_tokens'],wrap=len(g)==3))
    out=dict(tag=tag,resources=times,initial=exp['images'],task=exp['task'],answer=exp['answer'],
             high=exp['first_high_boundary'],peak_mm=exp['peak_rise_mm'],frames=pixels,
             controls=exp['segments'],decisions=exp['decisions'],end=exp['end'],service=calls)
    if not (exp['end']['locked'] or exp['end']['unknown']):
        trace=review(tag,group)
        out.update(refused_metrics=trace.get('refused_metrics',[]),boundaries=trace['boundaries'],turns=trace['turns'])
    return out

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    path,*tags=sys.argv[1:]
    assert tags==list(CASES)[:len(tags)]
    groups=counters(path)[0 if Path(path).name=='free-service.log' else 8:] # R04B201 prior 8 read-only requests
    i=0
    for t in tags:
        n=json.loads((root/(t+'-job.json')).read_bytes())['ledger']['requests']
        result=score(t,groups[i:i+n])
        i+=n
        if t==tags[0]:ref=result
        assert (result['initial'],result['task'])==(ref['initial'],ref['task'])
        print(t,n,result['peak_mm'],result['high'],result['end'].get('unknown'),flush=True)
        Path('r04b_checks',t+'-free.json').write_text(json.dumps(result,indent=1,ensure_ascii=False,allow_nan=False))
    Path('r04b_checks/free-service.log').write_text('\n'.join(line for group in groups[:i] for line in group)+'\n')

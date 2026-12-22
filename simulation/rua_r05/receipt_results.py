"""Post-run only. Separate first actionable decision, information timing and effect."""
from pathlib import Path
import json
from hashlib import sha256
from rua_r05.signal_history import check,audit,one
from rua_r05.signal_results import summarize
from rua_r05.signal_trial import RECEIPT_CASES,LOW_NATIVE, TASK
from rua_r05.review_exchange import attach


def analyze(root,enabled,profile='none'):
    result=audit(root)
    previous=None
    for turn in result['turns']:
        n=turn['epoch']
        wire=json.loads((root/f'{n}.wire').read_bytes())
        p=json.loads((root/f'candidate-{n}.json').read_bytes())
        ms=wire['messages']
        check(ms[1]==dict(role='user',content=TASK) and wire['reasoning_effort']==profile,'trial question/profile')
        expected=dict(wire,messages=[*ms[:2],ms[-1]])
        if enabled and previous:
            expected=attach(root,expected,previous,n,p['source'])
        check(wire==expected,'native read exposure')
        raw=json.loads((root/f'{n}.response').read_bytes())
        check(raw['usage']['total_tokens']==p['spent']==raw['usage']['completion_tokens']+
              p['audit']['expected'] and raw['model']=='qwen4','token identity')
        turn.update(native_pair=len(ms)==5,tokens=p['spent'],
                    visible_image_payload=[sha256(i['image_url']['url'].encode()).hexdigest()
                       for i in ms[-1]['content'] if i['type']=='image_url'],
                    send_to_ready_s=(p['ready_ns']-p['send_ns'])/1e9)
        previous=p
    return result


def batch(base,code,registered=RECEIPT_CASES):
    cases={k:(c,m) for k,(c,m,r) in registered.items()}
    out=summarize(base,cases)
    for z in out:
        tag=z['tag']
        c,m,r=registered[tag]
        binding=json.loads((base/'runs'/('g-attempt-'+tag)).read_bytes())
        check(binding['code']==code and (binding['condition'],binding['mode'],binding['native_read'])==(c,m,r),'freeze')
        profile=binding['reasoning_effort']
        check(profile==('low' if tag in LOW_NATIVE else 'none'),'expected reasoning')
        result=analyze(base/'runs'/z['run'],r,profile)
        visits=[t for t in result['turns'] if t['step']==20]
        check(sum(t['tokens'] for t in result['turns'])==z['root_tokens'],'cost')
        z.update(verified=result,read_count=len(visits),
                 repeated_frames=sum(t['repeated_capture'] for t in result['turns']),
                 ready_after_requested_frame_within_pick=bool(visits and z['ready_minus_prefix_end_s']<=0),
                 native_read=r)
    return out

if __name__=='__main__':
    import sys
    from rua_r05.signal_trial import REPAIRED_CASES
    cases=LOW_NATIVE if sys.argv[3:]==['low'] else REPAIRED_CASES if sys.argv[3:]==["repaired"] else RECEIPT_CASES
    print(json.dumps(batch(Path(sys.argv[1]),sys.argv[2],cases),indent=2,allow_nan=False))

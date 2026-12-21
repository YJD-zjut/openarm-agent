"""Independent measured clock join. Signed displacement is not proof of a causal onset."""
import gzip,json,sys,math
from r04a_watch_score import score
from r04_result import root,events,rows


def timing(tag):
    r=score(tag)
    n=r['handoff']
    d=root/tag
    log=events(tag)
    e,=[v for v in log if v['kind']=='watch_consume']
    clock={(v['kind'],v['step']):v for v in rows(d/'clock.jsonl')}
    lift=clock['sample',81]['ns']
    def ms(ns):return round((ns-lift)*1e-6,3)
    stamps=[]
    for i,h in enumerate(r['timeline'],1):
        q=json.loads((d/f'candidate-{i}.json').read_bytes())
        src=q['source']
        a=[src['received_ns'],h['send_ns'],h['response_ns'],h['ready_ns']]
        if h['source_step']!=10:
            # Writer logs publication after atomic rename, possibly after first read.
            a.insert(0,src['capture_ns'])
        assert sorted(a)==a
        stamps.append(dict(source=h['source_step'],kind=h['kind'],received=ms(src['received_ns']),
           publish=None if h['publish_ns'] is None else ms(h['publish_ns']),
           capture=None if h['capture_ns'] is None else ms(h['capture_ns']),
           send=ms(h['send_ns']),response=ms(h['response_ns']),ready=ms(h['ready_ns'])))
    out=dict(tag=tag,mode=r['mode'],relative_to_lift_ms=stamps,
             consume=ms(e['ns']),lift_boundary=ms(e['boundary_ns']),wait_steps=n-81)
    assert e['boundary_ns']<=e['ns']
    if r['yielded']:
        step,=r['yielded']
        tick=clock['yield_hold',step]
        notice=tick['notice']
        assert step==n and notice['ready_ns']==r['timeline'][-1]['ready_ns']
        last,=[x for x in rows(d/'control/audit.jsonl') if x['end']==step]
        check,=[x for x in log if x['kind']=='handoff_checked' and x['end']==step]
        assert notice['start']==last['start']==check['start'] and notice['epoch']==check['epoch']
        assert last['receipt']['status']=='segment_finished' and not last['error']
        assert notice['ready_ns']<=tick['ns']<=check['ns']<=e['ns']
        out.update(yield_step=step,remaining_hold_steps=last['cmd']['hold_steps']-(step-last['start']),
                   yield_after_ready_ms=(tick['ns']-notice['ready_ns'])*1e-6,
                   yield_receipt=last['receipt']['execution'])
    if not r['transfers']:return out
    cmd=next(x for x in rows(d/'control/audit.jsonl') if x['start']==n)
    dispatch,=[v for v in log if v['kind']=='dispatch' and v['execution']==cmd['receipt']['execution']]
    receipt,=[v for v in log if v['kind']=='receipt' and v['call_id']==e['review']['packet']['call'][0]]
    assert receipt['result']['execution']==dispatch['execution']
    finish=cmd['end']
    order=[e['ns'],dispatch['wall_ns'],clock['input',n+1]['ns'],clock['sample',finish]['ns'],receipt['wall_ns']]
    assert sorted(order)==order
    raw=list(map(json.loads,gzip.open(d/'a11.jsonl.gz')))
    xyz=[s['objects']['19']['xyz'] for s in raw if not s['terminal']]+[raw[-1]['objects']['19']['xyz']]
    assert len(xyz)==25*r['cost']['steps']+1
    dx=r['timeline'][-1]['arg'][0]
    hit=next((i for i in range(n*25+1,finish*25+1) if (xyz[i][0]-xyz[n*25][0])*dx>0),None)
    if hit is not None:
        index=(hit-1)//25+1
        out.update(first_signed_sim_ms=(hit-n*25)*2,
                   signed_wall_interval_ms=[ms(clock[k,index]['ns']) for k in ('input','sample')])
    out.update(dispatch=ms(order[1]),input=ms(order[2]),end=ms(order[3]),receipt=ms(order[4]),
               hold_drift_before_mm=1000*math.dist(xyz[81*25],xyz[n*25]),
               dx_move_mm=r['shift_dx_mm'],dx_final_mm=r['terminal_dx_mm'],
               last_50ms_speed_mm_s=20000*math.dist(xyz[-1],xyz[-26]))
    return out


if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([timing(k) for k in sys.argv[1:]],indent=2,allow_nan=False))

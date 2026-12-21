"""Only inspect the record available at the actual final response. No model or physics."""
import sys,json
from r03f_evidence import root,events
from r03g_ledger import audit


def check(tag):
    n=audit(tag,False)['requests']
    ev=events(tag)
    p=root/tag
    inputs=json.loads((p/f'{n}.wire.refs').read_bytes())['messages']
    current=json.loads(next(m['content'][0]['text'] for m in reversed(inputs)
        if isinstance(m['content'],list) and m['content'][0]['text'].startswith('{"snapshot":')))
    b=current['body']
    assert b['steps']==ev_steps(p)
    index=current['snapshot']['snapshot_id']
    ref=next(e for e in ev if e['kind']=='sample' and e['snapshot_id']==index)
    assert ref['state']['contact_checks']==b['contact_checks']
    note=inputs[2]['content']
    assert note.startswith('Historical references ')
    refs=json.JSONDecoder().raw_decode(note.partition('record. ')[2])[0]
    out=[]
    for r in refs:
        v=r.get('measured_surface_only_not_center')
        if not v:continue
        out.append(dict(index=r['index'],time_s=v['measured_sim_s'],xyz=v['world_m'],state=v['state_id']))
    return dict(tag=tag,turn=n,step=b['steps'],time_s=b['time'],snapshot=index,
         gap_m=b['gap_m'],contact=b['contact_checks'],measurements=out,
         final_text=json.loads((p/f'{n}.response').read_bytes())['choices'][0]['message']['content'])


def ev_steps(p):
    return len((p/'evaluation/trace.jsonl').read_bytes().splitlines())


if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([check(t) for t in sys.argv[1:]],indent=2))

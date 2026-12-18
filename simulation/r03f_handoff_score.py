import json,sys,math,gzip
from r03f_evidence import events,root
from r01_a11_score import assess

def check(tag):
    e=events(tag)
    match,=[v for v in e if v['kind']=='matched_prefix']
    path='evaluation/trace.jsonl'
    d=root/tag
    t=(d/path).read_bytes().splitlines()
    prefix=(root/match['parent']/path).read_bytes().splitlines()[:match['steps']]
    assert t[:len(prefix)]==prefix
    r,=[v['result'] for v in e if v['kind']=='receipt' and v['call_id']=='hold']
    old,=[v['before'] for v in e if v['kind']=='authorized' and v['id'].split('/')[0]==v['before']['id'][:32] and v['before']['steps']==len(prefix)]
    p=r['physical_feedback']
    assert p['accepted']['xyz']==old['eef'] and p['accepted']['quat']==old['quat']
    if e[-1]['unknown']:return dict(tag=tag,unknown=True)
    assert len(t)==len(prefix)+2 and p['actual_steps']==2
    rows=list(map(json.loads,gzip.open(d/'a11.jsonl.gz')))
    terminal=assess(rows[250:],'19')
    last=[a for a in rows if not a["terminal"] and a["key"][0]==r["execution"]]
    assert len(last)==50
    return dict(tag=tag,steps=len(t),status=r['status'],reason=r.get('reason'),
        max_tcp_mm=max(math.dist(x["tcp"],old["eef"])*1000 for x in last),
        residual_mm=1000*math.hypot(*p['target_minus_actual_world_m']),
        init_mm_s=1000*math.hypot(*old['grip_site_velocity_world_m_s']),
        end_mm_s=1000*math.hypot(*r['body']['grip_site_velocity_world_m_s']),
        terminal_only=terminal,first_u=json.loads(t[-2])['u'][:3])

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    for tag in sys.argv[1:]:print(json.dumps(check(tag)))

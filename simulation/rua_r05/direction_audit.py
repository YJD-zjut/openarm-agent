"""Panda post-run scan. Treat a stopped prefix separately from reaching the requested pose."""
import json,sys
from pathlib import Path
import numpy as np
from r01_b4_tracking import compare
from r01_shadow import Static
from rua_r05.signal_history import one,check


def audit(root):
    s=Static(root/'actual.xml')
    events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    trace=list(map(json.loads,(root/'evaluation/trace.jsonl').read_bytes().splitlines()))
    seg=one(e for e in map(json.loads,(root/'control/audit.jsonl').read_bytes().splitlines())
            if e['receipt']['execution']!='init')
    ctl=seg['receipt']
    exec_id=ctl['execution']
    rec=one(e['result'] for e in events if e['kind']=='receipt' and e['result'].get('execution')==exec_id)
    plan=one(e for e in events if e['kind']=='workspace_plan' and
             e['record']['prediction']['target']==rec['resolved'])
    s.reset(np.array(trace[9]['state'][1:s.m.nq+1]))
    ideal=np.array([s.fk(j)[0] for j in plan['joints']])
    rows=[r for r in map(json.loads,(root/'evaluation/a11.jsonl').read_bytes().splitlines()) if r['key'][0]==exec_id]
    check(not seg['errors'] and rows[-1]['terminal'] and len(trace)==10+ctl['steps']==rec['steps'],'incomplete')
    check(seg['scans']==seg['width']*ctl['steps'],'scans')
    pairs=[dict(index=r['index'],pair=p[:4]) for r in rows for p in r['pairs'] if any(b in s.robot for b in p[2:4])]
    measured=np.array([r['tcp'] for r in rows])
    tracking=compare(ideal,measured)
    servo=json.loads((root/'servo.json').read_bytes())
    cmds=np.array([r['u'][:3] for r in trace[10:]])
    check(len(servo)==len(cmds)-int(bool(ctl['first'])),'servo prefix')
    np.testing.assert_allclose(cmds[:len(servo)], [r['command'] for r in servo],rtol=0,atol=1e-12)
    check(np.all(np.abs(cmds)<=.53),'axis cap')
    changed=sum(not np.allclose(r['base'],r['command'],atol=1e-12,rtol=0) for r in servo)
    check(all(np.all(np.abs(r['command'])<=np.abs(r['base'])) for r in servo),'increased command')
    return dict(run=root.name,target=rec['resolved'],status=rec['status'],steps=ctl['steps'],
                servo_rows=len(servo),changed_prefix=changed,first_u=servo[0]['command'],max_mm=tracking['max_cross_track']*1000,
                terminal_error_mm=float(np.linalg.norm(rec['target_minus_actual_world_m'])*1000),
                scans=seg['scans'],robot_pair_samples=len(pairs),first=pairs[:1])


if __name__=='__main__':
    print(json.dumps([audit(Path(p)) for p in sys.argv[1:]],indent=2))

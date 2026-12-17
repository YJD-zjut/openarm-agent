"""Independent accounting of frozen S01 evidence, without physics or model calls."""
import argparse,hashlib,json,math
from pathlib import Path

def lines(p):return [json.loads(l) for l in p.read_text().splitlines()]
def audit(root):
    out={}; traces=[];commands=[]
    for name in ('S01-default','S01-default-change','S01-fine-change-v2'):
        p=root/name;ledger=lines(p/'control/audit.jsonl');trace=lines(p/'evaluation/trace.jsonl')
        scans=0;end=0;segments=[]
        for a in ledger:
            assert a['start']==end and a['end']>=end
            end=a['end'];steps=a['end']-a['start'];r=a['receipt']
            assert r['steps']==steps and a['scans']==25*steps
            assert r['status']=='segment_finished' and not a['error'] and r['first'] is None
            assert abs(a['end46']['time']-.05*end)<1e-9
            item={'steps':steps,'execution':r['execution'],'error':a['error']}
            if a['cmd']:
                delta=[u-v for u,v in zip(a['cmd']['xyz'],a['end46']['eef'])]
                item['position_residual_m']=math.sqrt(sum(v*v for v in delta))
                item['criteria']=a.get('motion_criteria',{'position_m':.003,'rotation_rad':.045})
                assert item['position_residual_m']<item['criteria']['position_m']
            scans+=a['scans'];segments.append(item)
        assert end==len(trace) and [r['step'] for r in trace]==list(range(1,end+1))
        for file,sha in json.loads((p/'files.json').read_text()).items():
            if (p/file).is_file():assert hashlib.sha256((p/file).read_bytes()).hexdigest()==sha
        out[name]={'steps':end,'scans':scans,'segments':segments}
        traces.append(trace[:39]);commands.append([a['cmd'] for a in ledger])
    assert traces[0]==traces[1]==traces[2]
    assert commands[1]==commands[2]
    out['first_39_physical_control_steps_identical']=True
    out['default_fine_nominal_commands_identical']=True
    out['scope']='read-only original execution evidence; not independent physical replication or Agent tool availability'
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path)
    print(json.dumps(audit(p.parse_args().root),indent=2))

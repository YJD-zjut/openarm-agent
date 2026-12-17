"""B19. Retrospective audit of observed pre-gripper absolute zero-yaw moves.
No dispatch, no dynamics. Score direct overlap against contact latch separately
from endpoint residual. Preserve B17 development rows as separate stratum.
"""
import json
from pathlib import Path
import numpy as np
import mujoco as mj
from r01_b17 import compare

cases = ['5ea0ab19','73bc58d7','5d23b1bb','54e726d8','fd49863a','6a10197a','2b2a9fd7','4d90dbf7','73cbe6fb']

def audit(d):
    model=mj.MjModel.from_xml_path(str(d/'actual.xml'))
    packets=list(map(json.loads,(d/'source.jsonl').read_text().splitlines()))
    effects=[e['result'] for path in d.glob('*.jsonl') for e in map(json.loads,path.read_text().splitlines()) if e.get('kind')=='effect']
    step=10
    for f in sorted(d.glob('*.response'),key=lambda p:int(p.stem)):
        msg=json.loads(f.read_bytes())['choices'][0]['message']
        for call in msg.get('tool_calls') or []:
            tool=call['function']
            if tool['name']=='gripper':return
            if tool['name']!='move':continue
            cmd=json.loads(tool['arguments'])
            effect=effects.pop(0)
            if cmd['frame']!='world' or cmd['yaw_world_rad']!=0:
                step=effect['steps']
                continue
            packet=max(p['packet'] for p in packets if p['last_step']==step)
            if "resolved" not in effect:
                print(json.dumps(dict(run=d.name,turn=int(f.stem),excluded="no resolved target",effect=effect["reason"] or effect["status"])),flush=True)
                step=effect["steps"]
                continue
            assert np.allclose(effect['resolved']['xyz'],cmd['xyz_m'],atol=1e-9,rtol=0)
            with np.load(d/f'{packet}.npz',allow_pickle=False) as data:
                assert int(data['steps'])==step
                result=compare(model,data,cmd,rigid=True)
            yield dict(run=d.name,turn=int(f.stem),packet=packet,start=step,command=cmd,
                       development=step==10 and d.name[:8] in ('5ea0ab19','fd49863a','6a10197a'),
                       effect=effect['reason'] or effect['status'],plan=result)
            step=effect['steps']

if __name__=='__main__':
    for prefix in cases:
        run,=Path('runs').glob(prefix+'*')
        for record in audit(run):
            print(json.dumps(record),flush=True)

"""Offline IPC replay only; opens no CAN socket, sends no ROS command."""
import json,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from left_can_receiver_process import Receiver


def run(fixture, output, expect_fault, busy=False):
    receiver=Receiver(output,replay=fixture,bus='can0')
    begin=time.monotonic();snapshot=None
    try:
        while time.monotonic()-begin<3:
            try:snapshot=receiver.snapshot()
            except RuntimeError:time.sleep(.005);continue
            if snapshot['frames']>0:break
        assert snapshot and snapshot['frames']>0
        if busy:
            before=snapshot['frames'];time.sleep(.2);snapshot=receiver.snapshot()
            assert snapshot['frames']>before+100,'Child reception blocked with parent'
        count=sum(1 for _ in fixture.open())
        while time.monotonic()-begin<4:
            snapshot=receiver.snapshot()
            if snapshot['frames']==count:break
            time.sleep(.005)
        assert snapshot['frames']==count
        if expect_fault:
            assert snapshot['fault'] and 'gap' in snapshot['fault']['reason'].lower()
        else:assert snapshot['fault'] is None,snapshot['fault']
    finally:receiver.close()
    saved=json.loads((output/'receiver_outcome.json').read_text())
    assert saved['CAN_sends']==0 and saved['simulation'] and saved['normal_stop']
    assert sum(1 for _ in (output/'raw_can.jsonl').open())==count
    return {'frames':count,'fault':snapshot['fault'],'raw_saved':True,'CAN_sends':0}

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);fixture=root/'static.jsonl';rows=[]
    for k in range(60):
        for joint in range(1,8):
            stamp=100+k*.01+joint*.0003
            # Existing decoder format: zero-ish positions/speeds, state1.
            rows.append({'t':stamp,'id':joint+16,'data':bytes([0x10+joint,0x80,0x00,0x7f,0xf7,0xff,20,20]).hex()})
    fixture.write_text(''.join(json.dumps(r)+'\n' for r in rows))
    healthy=run(fixture,root/'healthy',False,busy=True)
    source=Path('logs/cartesian_A_open_guard_20261112_02')
    trigger=json.loads((source/'outcome.json').read_text())['fault']['current']['t']
    history=[json.loads(line) for line in (source/'raw_can.jsonl').open()]
    selected=[r for r in history if trigger-.3<=r['t']<=trigger+.08]
    failure=root/'historical_gap.jsonl';failure.write_text(''.join(json.dumps(r)+'\n' for r in selected))
    replay=run(failure,root/'failure',True)
    output={'passed':True,'hardware_IO':False,'healthy_parent_busy_200ms':healthy,'historical_gap_still_halts':replay,'note':'Replay validates IPC and preservation of original host gap gates; not proof all live scheduling gaps are eliminated. Parent 60ms gate remains unchanged.'}
    Path('results/cartesian_outer_loop/independent_receiver_offline_20261112.json').write_text(json.dumps(output,indent=2)+'\n')
    print(json.dumps(output,indent=2))

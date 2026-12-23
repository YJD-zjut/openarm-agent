"""Recompute physical clock handoff from the immutable D074–079 compact archive."""
from pathlib import Path
import tarfile,json,hashlib
from math import dist
from rua_r05.signal_history import one,check
from r01_a11_score import SIDE
base=Path(__file__).resolve().parents[1]/'D074-079'
path=base/'paired12.tar.xz'
check(hashlib.sha256(path.read_bytes()).hexdigest()==json.loads((base/'handoff.json').read_bytes())['sha256'],'pack')
cases=json.loads((base/'results.json').read_bytes())
metrics={}
with tarfile.open(path) as arc:
    for z in cases:
        def lines(k):
            return list(map(json.loads,arc.extractfile('runs/'+z['run']+'/'+k).read().splitlines()))
        clock=lines('clock.jsonl')
        audits=lines('control/audit.jsonl')
        physical=lines('evaluation/a11.jsonl')
        def at(step,kind='sample'):
            return one(x for x in clock if x.get('step')==step and x['kind']==kind)
        def state(step):
            return one(r for r in physical if r['terminal'] and r['time']==at(step)['sim'])
        n=z['consumed_step']
        end=at(81)
        turn=z['verified']['turns'][-1]
        check(z['observed_step']==20 and z['read_count']==1 and z['verified']['verified_moves_after_consume']==1,'decision')
        check(end['ns']==z['prefix_end_ns'] and z['final_call'][1]=='shift_world','pick')
        shift=one(a for a in audits if a['start']==n)
        delta=z['final_call'][2]['delta_m']
        check(dist([x+y for x,y in zip(at(n)['eef'],delta)],shift['cmd']['xyz'])<1e-12,'target')
        check(shift['receipt']['status']=='segment_finished' and shift['end']==one(z['outcome'])['step'],'outcome')
        pending=[a for a in audits if 81<=a['start']<n]
        check(all('hold_steps' in a['cmd'] and a['receipt']['status']=='segment_finished' for a in pending)
            and sum(a['end']-a['start'] for a in pending)==n-81,'hold')
        ctrl=at(n+1,'input')
        check(ctrl['ns']>=max(z['ready_ns'],end['ns']) and ctrl['u'][0]*delta[0]>0,'first control')
        phases=[state(81),state(n),state(shift['end']),physical[-1]]
        post=[r for r in physical if r['time']>=end['sim']]
        check(all(not r['objects']['19']['links'] and {SIDE[g] for g,b,ok in r['fingers'] if b==19 and ok}=={0,1} for r in post),'carry')
        coords=[r['objects']['19']['xyz'] for r in phases]
        metrics[z['tag']]=dict(signal=z['condition'],mode=z['mode'],held_steps=n-81,
            held_sim_s=at(n)['sim']-end['sim'],first_control_step=n+1,
            first_control_after_pick_s=(ctrl['ns']-end['ns'])/1e9,
            ready_after_pick_s=(z['ready_ns']-end['ns'])/1e9,
            hold_drift_mm=1000*dist(*coords[:2]),shift_dx_mm=1000*(coords[2][0]-coords[1][0]),
            final_dx_from_pick_mm=1000*(coords[-1][0]-coords[0][0]),tokens=z['root_tokens'],
            frame20=turn['visible_image_payload'],instruction_delta=delta)
for k in ('cue','same','other'):
    a,b=(one(r for r in metrics.values() if r['signal']==k and r['mode']==m) for m in ('live','serial'))
    check(a['frame20']==b['frame20'] and a['instruction_delta']==b['instruction_delta'],'not matched')
print(json.dumps(metrics,indent=2))

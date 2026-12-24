"""Offline delta review of original lift timing and old correction opportunities."""
import hashlib,json,math,os,re,tarfile
from pathlib import Path

rt=Path(os.environ['OPENARM_SIM_ROOT'])
jobs=rt/'R05M-jobs'
d=rt/'R05M-sources/I01-D168169'
load=lambda p:json.loads(p.read_bytes())
sha=lambda x:hashlib.sha256(x).hexdigest()
p19=load(jobs/'I01-P19/audit.json')
metrics=load(d/'metrics.json')
archive=d.parent/'I01-E06/paired12.tar.xz'
assert sha(archive.read_bytes())==p19['archive_sha256']
wanted={'clock.jsonl','control/audit.jsonl','evaluation/a11.jsonl'}
raw={}
with tarfile.open(archive,'r|xz') as t:
    for m in t:
        if m.isfile() and '/'.join(m.name.split('/')[2:]) in wanted:
            raw[m.name]=t.extractfile(m).read()
cases={}
for tag,z in p19['cases'].items():
    def rows(name):
        return list(map(json.loads,raw['runs/'+z['run']+'/'+name].splitlines()))
    audits=rows('control/audit.jsonl')
    shift,=[u for u in audits if u['receipt']['execution']==z['dispatch_execution']]
    n=shift['start']
    assert n>=81 and shift['receipt']['status']=='segment_finished'
    waits=[u for u in audits if 81<=u['start']<n]
    assert all('hold_steps' in u['cmd'] and u['receipt']['status']=='segment_finished' for u in waits)
    assert sum(u['receipt']['steps'] for u in waits)==n-81
    clock={(x['step'],x['kind']):x for x in rows('clock.jsonl') if x['kind'] in ('input','sample')}
    end=clock[81,'sample']
    first=clock[n+1,'input']
    ready=z['requests'][-1]['ready']
    delta=z['requested_delta_m']
    assert first['ns']>=max(ready,end['ns']) and first['u'][0]*delta[0]>0
    assert math.dist([a+b for a,b in zip(clock[n,'sample']['eef'],delta)],shift['cmd']['xyz'])<1e-12
    post=[r for r in rows('evaluation/a11.jsonl') if r['time']>=end['sim']]
    for r in post:
        assert not r['objects']['19']['links']
        assert {(g-14)//2 for g,b,ok in r['fingers'] if ok and b==19}=={0,1}
    terminal={x['time']:x['objects']['19']['xyz'] for x in post if x['terminal']}
    point=lambda j:terminal[clock[j,'sample']['sim']]
    dx=1000*(point(shift['end'])[0]-point(n)[0])
    vals=dict(held_steps=n-81,held_sim_s=clock[n,'sample']['sim']-end['sim'],
              first_control_step=n+1,first_control_after_pick_s=(first['ns']-end['ns'])/1e9,
              ready_after_pick_s=(ready-end['ns'])/1e9,hold_drift_mm=1000*math.dist(point(81),point(n)),
              shift_dx_mm=dx,tokens=z['tokens'])
    if tag in metrics:
        assert all(math.isclose(metrics[tag][k],v,abs_tol=1e-10) for k,v in vals.items())
    cases[tag]=dict(**vals,samples=len(post),direction_matches=dx*delta[0]>0)
pairs=[]
for condition in ('cue','same','other'):
    live,serial=[[k for k in metrics if p19['cases'][k]['condition']==condition and
                  p19['cases'][k]['mode']==mode].pop() for mode in ('live','serial')]
    x,y=[p19['cases'][k] for k in (live,serial)]
    assert x['frames']==y['frames'] and x['requested_delta_m']==y['requested_delta_m']
    pairs.append(dict(condition=condition,live=live,serial=serial,
                      saved_steps=cases[serial]['held_steps']-cases[live]['held_steps'],
                      saved_wall_s=cases[serial]['first_control_after_pick_s']-cases[live]['first_control_after_pick_s']))
assert len(cases)==12 and sum(a['saved_steps'] for a in pairs)==92
s=jobs/'I01-E01/review-compact.tar.xz'
assert sha(s.read_bytes())=='737a5ed868ce53aeb22a071202780177f7d76f081661715de18af2ab85b60e47'
with tarfile.open(s,'r|xz') as t:
    blobs={m.name:t.extractfile(m).read() for m in t if m.isfile() and (m.name.startswith('S001/') or m.name.endswith('.b64'))}
inv={x['path']:x['sha256'] for x in load(d/'S001-inventory.json')['files']}
def original(name):
    key='S001/'+name
    b=blobs.get(key)
    if b is None:
        b=re.sub(rb'@R02PNG([0-9a-f]{64})@',lambda m:blobs[m[1].decode()+'.b64'],blobs[key+'.refs'])
    assert sha(b)==inv[name]
    return json.loads(b)
records=[]
for n in range(15,24):
    for c in original(f'{n}.response')['choices'][0]['message']['tool_calls']:
        reply,=[json.loads(m['content']) for m in original(f'{n+1}.wire')['messages'] if m.get('tool_call_id')==c['id']]
        records.append(dict(turn=n,id=c['id'],name=c['function']['name'],args=json.loads(c['function']['arguments']),
                            feedback={k:reply[k] for k in ('status','reason','ref','actual_steps','execution','target_minus_actual_world_m') if k in reply}))
assert len(records)==12
for old,new in [(15,16),(20,22)]:
    a,b,c=[next(r for r in records if r['turn']==n) for n in (old,new,new+1)]
    assert a['feedback']==dict(status='not_started',reason='invalid_contract')
    assert 'orientation' in b['args'] and not {'orientation','yaw_world_rad'}&a['args'].keys()
    assert (a['args']=={k:v for k,v in b['args'].items() if k!='orientation'})==(old==15)
    assert b['feedback']['ref']==c['args']['ref'] and c['feedback']['status']=='partial'
    assert c['feedback']['actual_steps']==54 and c['feedback']['reason']=='endpoint_residual'
out=dict(cases=cases,pairs=pairs,corrections=records,scope='Original P19 packet and image bindings reused; no new interventions, model or dynamics.')
Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2))
print(pairs)
